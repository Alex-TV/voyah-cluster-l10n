#!/bin/sh
# Root boot hook on the QNX cluster guest (runs from /scripts/startup.sh).
#
# The whole system filesystem (/ including /root and /usr/share/theme) is
# a read-only IFS image, so it has to be remounted read-write before
# anything can be written there - including the ssh key for root.
#
# 1. remount the system fs read-write;
# 2. plant an ssh public key for root;
# 3. install every patched bundle found in /var/patches into the matching
#    theme directory.  With an empty /var/patches nothing is replaced and
#    the cluster runs on the stock bundles.
#
# LAYOUT
#   /var/patches/<theme>/<name>.kzb    e.g. /var/patches/0/gauge_normal.kzb
#   /var/patches/common/<name>.kzb      e.g. /var/patches/common/kanzi-hmi-mainpoint.kzb
#   /var/authorized_keys                root's ssh public key
#   /var/stock_pristine/<theme>-<name>.kzb   untouched originals
#
# ROLLBACK
#   sh /var/rollback.sh
#
# NOTE: the boot image has little free space (~135 MB), so only patch the
# themes that are really needed.

LOG=/var/devtest.log
exec >>"$LOG" 2>&1

echo "==================== devtest $(date) ===================="

# 1) make the system filesystem writable
mount -u -o rw / 2>&1
echo "remount rc=$?"

# 2) keep a root shell available for further work
mkdir -p /root/.ssh 2>&1
cp -f /var/authorized_keys /root/.ssh/authorized_keys 2>&1
chmod 700 /root/.ssh 2>&1
chmod 600 /root/.ssh/authorized_keys 2>&1
echo "ssh key: $(ls -l /root/.ssh/authorized_keys 2>&1)"

# 3) install the patched bundles that exist
found=0
for src in /var/patches/*/*.kzb; do
    [ -f "$src" ] && found=1
done

if [ "$found" = "0" ]; then
    echo "/var/patches пуст - работаем на штатных бандлах"
else
    for src in /var/patches/*/*.kzb; do
        [ -f "$src" ] || continue
        dir=$(basename "$(dirname "$src")")
        name=$(basename "$src")
        if [ "$dir" = "common" ]; then
            dst="/usr/share/theme/common/$name"
        else
            dst="/usr/share/theme/$dir/$name"
        fi
        if [ -f "$dst" ]; then
            cp -f "$src" "$dst" 2>&1
            echo "installed $dst rc=$? size=$(wc -c < $dst)"
        else
            echo "нет целевого файла $dst - пропуск"
        fi
    done
    sync
fi

df -h / 2>&1 | head -2
echo "==================== devtest done ===================="
