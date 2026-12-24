#!/bin/sh
set -eu

: "${GATEWAY_INTERNAL_CIDR:?GATEWAY_INTERNAL_CIDR must be configured}"

iptables -P INPUT DROP
iptables -F INPUT
iptables -A INPUT -i lo -j ACCEPT
iptables -A INPUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
iptables -A INPUT -s "$GATEWAY_INTERNAL_CIDR" -j ACCEPT
iptables -A INPUT -p tcp --dport 8000 -j ACCEPT

iptables -P OUTPUT DROP
iptables -F OUTPUT
iptables -A OUTPUT -o lo -j ACCEPT
iptables -A OUTPUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
iptables -A OUTPUT -d 127.0.0.11/32 -p udp --dport 53 -j ACCEPT
iptables -A OUTPUT -d 127.0.0.11/32 -p tcp --dport 53 -j ACCEPT
iptables -A OUTPUT -d "$GATEWAY_INTERNAL_CIDR" -j ACCEPT

chown -R 10001:10001 /data
exec setpriv --bounding-set=-all --no-new-privs --reuid=10001 --regid=10001 --clear-groups "$@"
