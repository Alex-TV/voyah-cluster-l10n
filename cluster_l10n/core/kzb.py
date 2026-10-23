"""Read and rewrite Kanzi locale tables inside cluster bundles (.KZB and KZBF).

Both containers keep every resource at an absolute offset, so a bundle must
never change size.  All Locales/<name> tables sit in one contiguous region;
only "english" and "chinese" are ever requested by gauge/point/light, so the
other tables can share data and free room for a longer custom table.
"""
import re
import struct

LOCALE_TYPE = 0x852
TEXT_PREFIX = 'res-text:///'
#: strings that are not user-visible text (style links and bare numbers), kept
#: verbatim when localizing so layout values and font references stay intact.
CJK = re.compile('[　-〿一-鿿＀-￯]')


def is_text(value):
    """A translatable string: a res-text payload that is not a bare number."""
    return value.startswith(TEXT_PREFIX) and not is_number(value[len(TEXT_PREFIX):])


def is_number(s):
    return re.fullmatch(r'\s*-?[\d.]+\s*', s) is not None


def strip_prefix(value):
    return value[len(TEXT_PREFIX):] if value.startswith(TEXT_PREFIX) else value


class Locale:
    def __init__(self, name, rec, off, size):
        self.name, self.rec, self.off, self.size = name, rec, off, size


class Bundle:
    def __init__(self, data, name_hint='<bundle>', full=True):
        # `full=False` parses only the directory from a file *prefix* (the
        # tables themselves may be absent); used to locate a slot's byte range
        # before fetching just that range.
        self.d = bytearray(data)
        self.name_hint = name_hint
        self.full = full
        self.kzbf = self.d[:4] == b'KZBF'
        self.locales = self._kzbf_locales() if self.kzbf else self._kzb_locales()

    # --- containers -------------------------------------------------------

    def _kzb_locales(self):
        d = self.d
        i = d.find(b'\x00\x07Locales\x00')
        if i < 0:
            return []
        p = (i + 2 + 7 + 3) & ~3
        limit = len(d) if self.full else 1 << 31
        for start in range(p, p + 64, 4):
            off, sz, ty, fl = struct.unpack_from('>IIII', d, start)
            if ty == LOCALE_TYPE and off + sz <= limit:
                p = start
                break
        out = []
        while True:
            off, sz, ty, fl = struct.unpack_from('>IIII', d, p)
            if ty != LOCALE_TYPE:
                break
            n = struct.unpack_from('>H', d, p + 16)[0]
            out.append(Locale(d[p + 18:p + 18 + n].decode(), p, off, sz))
            p = (p + 18 + n + 3) & ~3
        return out

    def _kzbf_locales(self):
        d = self.d
        n = struct.unpack_from('<I', d, 8)[0]
        p = 12 + n
        cnt = struct.unpack_from('<I', d, p)[0]
        p += 4
        names = []
        for _ in range(cnt):
            e = d.index(b'\0', p)
            names.append(d[p:e].decode('utf-8'))
            p = e + 1
        assert struct.unpack_from('<I', d, p)[0] == cnt, 'KZBF record count mismatch'
        t = p + 4
        out = []
        for i, name in enumerate(names):
            if name.startswith('/Locales/'):
                rec = t + 24 * i
                idx, fl, off, sz, z, usz = struct.unpack_from('<IIIIII', d, rec)
                assert idx == i and sz == usz, 'unexpected KZBF record %s' % name
                out.append(Locale(name[9:], rec, off, sz))
        return out

    def locale(self, name):
        for loc in self.locales:
            if loc.name == name:
                return loc
        return None

    def set_record(self, loc, off, size):
        if self.kzbf:
            struct.pack_into('<II', self.d, loc.rec + 8, off, size)
            struct.pack_into('<I', self.d, loc.rec + 20, size)
        else:
            struct.pack_into('>II', self.d, loc.rec, off, size)
        loc.off, loc.size = off, size

    # --- tables -----------------------------------------------------------
    # .KZB: 20 zero bytes, u32 LE pair count, then u16 LE length + utf-8,
    #       each string padded to 4 bytes (relative to the table start); the
    #       record size is 4 bytes short of the serialized length.
    # KZBF: 16 zero bytes, u32 LE pair count, then NUL-terminated strings.

    def read_table(self, loc):
        d, off = self.d, loc.off
        pairs = []
        if self.kzbf:
            cnt = struct.unpack_from('<I', d, off + 16)[0]
            p = off + 20
            for _ in range(cnt):
                e = d.index(b'\0', p)
                f = d.index(b'\0', e + 1)
                pairs.append((d[p:e].decode('utf-8'), d[e + 1:f].decode('utf-8')))
                p = f + 1
        else:
            cnt = struct.unpack_from('<I', d, off + 20)[0]
            p = off + 24

            def rd(p):
                n = struct.unpack_from('<H', d, p)[0]
                return d[p + 2:p + 2 + n].decode('utf-8'), off + ((p - off + 2 + n + 3) & ~3)

            for _ in range(cnt):
                k, p = rd(p)
                v, p = rd(p)
                pairs.append((k, v))
        return pairs

    def build_table(self, pairs):
        """Return (blob, record_size) for a table holding `pairs`."""
        if self.kzbf:
            out = bytearray(16) + struct.pack('<I', len(pairs))
            for k, v in pairs:
                out += k.encode('utf-8') + b'\0' + v.encode('utf-8') + b'\0'
            return bytes(out), len(out)
        out = bytearray(20) + struct.pack('<I', len(pairs))
        for k, v in pairs:
            for s in (k, v):
                b = s.encode('utf-8')
                assert len(b) < 0x10000
                out += struct.pack('<H', len(b)) + b
                out += b'\0' * (-len(out) % 4)
        return bytes(out), len(out) - 4

    def table_span(self, loc):
        """Bytes the table really occupies in the file (see build_table)."""
        return loc.size if self.kzbf else loc.size + 4

    def region(self):
        """(start, end) of the contiguous locale region; asserts contiguity."""
        locs = sorted(self.locales, key=lambda l: l.off)
        start = locs[0].off
        p = start
        for loc in locs:
            p = self._align(p)
            assert loc.off == p, 'locale tables are not contiguous at %s' % loc.name
            p += self.table_span(loc)
        return start, self._align(p)

    def _align(self, p):
        """KZBF resources start on 4-byte boundaries; .KZB ones are packed."""
        return (p + 3) & ~3 if self.kzbf else p

    # --- rewrite ----------------------------------------------------------

    def repack(self, tables, keep=('chinese',), alias_to='neutral'):
        """Rewrite the contiguous locale region in place, same file size.

        `tables`    locale name -> [(key, value)] to serialize fresh (the slot
                    being localized, e.g. {'english': pairs}).
        `keep`      locale names kept with their own stock data (donors that
                    must stay real, always including the alias target).
        `alias_to`  a kept locale every other ("donated") locale points at, so
                    its freed bytes become headroom for the new tables.

        Returns the number of free bytes left in the region after packing.
        """
        start, end = self.region()
        originals = {l.name: bytes(self.d[l.off:l.off + self.table_span(l)]) for l in self.locales}
        blobs = {name: self.build_table(pairs) for name, pairs in tables.items()}
        if alias_to not in self.locale_names:
            raise ValueError('alias target %r is not a locale in this bundle' % alias_to)
        # lay out: alias table first, then the other kept/new tables; donated
        # locales get no data of their own and reuse the alias table.
        ordered = [alias_to]
        ordered += [n for n in list(keep) + list(tables) if n != alias_to and n not in ordered]
        layout, p = {}, start
        for name in ordered:
            p = self._align(p)
            blob, size = blobs.get(name) or (originals[name], self.locale(name).size)
            if p + len(blob) > end:
                raise ValueError('locale region overflow in %s: need %d more bytes'
                                 % (self.name_hint, p + len(blob) - end))
            self.d[p:p + len(blob)] = blob
            layout[name] = (p, size)
            p += len(blob)
        self.d[p:end] = bytes(end - p)
        alias = layout[alias_to]
        for loc in self.locales:
            self.set_record(loc, *layout.get(loc.name, alias))
        return end - p

    @property
    def locale_names(self):
        return [l.name for l in self.locales]
        return end - p
