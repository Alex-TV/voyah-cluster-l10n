#!/bin/sh
# Restore the stock (untouched) theme bundles on the QNX cluster guest.
# The pristine originals live in /var/stock_pristine (they were taken
# from the firmware image, not from the modified partition).
#
#   sh /var/rollback.sh
LOG=/var/rollback.log
exec >>"$LOG" 2>&1

echo "==================== rollback $(date) ===================="
mount -u -o rw / 2>&1

n=0
for f in /var/stock_pristine/*; do
    [ -f "$f" ] || continue
    b=$(basename "$f")
    t=${b%%-*}
    n=${b#*-}
    if [ "$t" = "common" ]; then
        dst="/usr/share/theme/common/$n"
    else
        dst="/usr/share/theme/$t/$n"
    fi
    if [ -f "$dst" ]; then
        cp -f "$f" "$dst" 2>&1
        echo "restored $dst rc=$? size=$(wc -c < $dst)"
    else
        echo "нет $dst - пропуск"
    fi
done
sync
echo "восстановлено файлов: $n"
df -h / 2>&1 | head -2
echo "==================== rollback done ===================="
