#!/bin/sh
# Is the QNX SDP ready? This script only looks; it changes nothing.
# Run first:  . ~/qnx800/qnxsdp-env.sh
fail=0
check() {  # name, command
    if sh -c "$2" >/dev/null 2>&1; then echo "OK       $1"
    else echo "MISSING  $1"; fail=1; fi
}
check "environment (QNX_HOST, QNX_TARGET)" '[ -n "$QNX_HOST" ] && [ -n "$QNX_TARGET" ]'
check "qcc compiler"        'command -v qcc'
check "x86_64 build target" 'qcc -V 2>&1 | grep -q gcc_ntox86_64'
check "mkqnximage"          'command -v mkqnximage'
check "slog2 library"       'ls "$QNX_TARGET"/x86_64/usr/lib/libslog2.* "$QNX_TARGET"/x86_64/lib/libslog2.*  2>/dev/null | grep -q .'
check "QEMU"                'command -v qemu-system-x86_64'
check "KVM access"          '[ -r /dev/kvm ] && [ -w /dev/kvm ]'
[ $fail = 0 ] && echo "Ready: make qnx" || echo "Not ready yet (see MISSING above)."
exit $fail
