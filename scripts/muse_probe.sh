#!/usr/bin/env bash
# Tries the package osone-muse on this computer, the way OSone uses it: install it, set Muse up through the
# helper (Meta's own installer, for the account osone-muse), look at what is there, then remove everything.
# For a test computer (a GitHub runner): it installs and removes system packages and needs sudo.
# No Muse account is used: the token has the right shape but is made up, so pairing is not tried.
# Usage: scripts/muse_probe.sh apps/desktop/dist/osone-muse_<version>_all.deb
set -uo pipefail
deb="${1:?the .deb to try}"
fails=0
ok() { echo "ok: $*"; }
bad() { echo "FAIL: $*"; fails=$((fails + 1)); }
note() { echo "note: $*"; }
check() { local what="$1"; shift; if "$@" >/dev/null 2>&1; then ok "$what"; else bad "$what"; fi; }
me="$(id -un)"
token="mgst_$(printf 'a%.0s' $(seq 1 42))A"   # the shape of a token, not a real one

echo "== install the package"
sudo apt-get update -qq
if sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "./$deb" >/tmp/muse-apt.log 2>&1; then ok "apt installs osone-muse with what it depends on"; else bad "apt install"; tail -20 /tmp/muse-apt.log; fi
check "the account osone-muse exists" id osone-muse
if id -nG osone-muse | tr ' ' '\n' | grep -qxE 'sudo|admin|wheel'; then bad "osone-muse is in an administrator group"; else ok "osone-muse is in no administrator group"; fi
if sudo -n -l -U osone-muse 2>/dev/null | grep -q "(ALL"; then bad "osone-muse may use sudo"; else ok "osone-muse may not use sudo"; fi
check "the helper, the status script and the command are there" test -x /usr/lib/osone-muse/osone-muse-helper -a -x /usr/lib/osone-muse/osone-muse-status -a -x /usr/lib/osone-muse/osone-muse-command
check "the SDK is the pinned one" grep -q "6a1630e38ee1444b648beea70b02a2ef10bc9ac1" /usr/share/osone-muse/sdk/SOURCE
if find /usr/share/osone-muse /usr/lib/osone-muse -type f \( -name '*.png' -o -name '*.gif' -o -name '*.jpg' -o -name '*.webp' -o -name '*.svg' \) | grep -q .; then bad "the package holds pictures"; else ok "no picture of Meta is in the package"; fi
if command -v pkaction >/dev/null; then
  check "polkit knows the two actions" bash -c "pkaction --action-id eu.getosone.muse.manage && pkaction --action-id eu.getosone.muse.status"
  pkaction --verbose --action-id eu.getosone.muse.manage | grep -q "implicit active:.*auth_admin" && ok "setting up asks for the administrator's password" || bad "the manage action does not ask for a password"
else
  note "pkaction is not installed here; the polkit actions were not looked at"
fi
if systemctl is-active --quiet musegadget.service 2>/dev/null || [ -e /opt/musegadget ]; then bad "something of Muse runs right after installing the package"; else ok "installing the package starts nothing and installs nothing of musegadget"; fi

echo "== the helper refuses what it should"
if echo "mgst_wrong" | sudo /usr/lib/osone-muse/osone-muse-helper setup >/tmp/muse-refuse.log 2>&1; then bad "a token of the wrong shape was accepted"; else ok "a token of the wrong shape is refused"; fi
if echo "" | sudo /usr/lib/osone-muse/osone-muse-helper setup >/tmp/muse-refuse.log 2>&1; then bad "setup ran without any token"; else ok "without a token nothing is set up"; fi
if /usr/lib/osone-muse/osone-muse-helper setup </dev/null >/dev/null 2>&1; then bad "the helper ran without root"; else ok "the helper needs root"; fi

echo "== set Muse up (Meta's installer, for the account osone-muse)"
# Meta's installer wants /opt to belong to root alone, as on Ubuntu Desktop. A GitHub runner's /opt is open.
# It also carries access lists that make everything created below it writable for everyone; Ubuntu Desktop has none.
if [ "$(stat -c %U:%a /opt)" != "root:755" ]; then note "/opt is $(stat -c %U:%a /opt) on this test computer; set to root:755 as on Ubuntu Desktop"; sudo chown root:root /opt; sudo chmod 755 /opt; fi
if command -v getfacl >/dev/null && getfacl -p /opt 2>/dev/null | grep -q "^default:"; then note "/opt has default access lists on this test computer; removed, as on Ubuntu Desktop"; sudo setfacl -b -k /opt; fi
set_up=0
if echo "$token" | sudo PKEXEC_UID="$(id -u)" /usr/lib/osone-muse/osone-muse-helper setup >/tmp/muse-setup.log 2>&1; then
  ok "the helper set musegadget up"; set_up=1
else
  bad "the helper could not set musegadget up (see the log below)"
fi
sed -e 's/\x1b\[[0-9;]*[A-Za-z]//g' /tmp/muse-setup.log | tail -40
if [ "$set_up" != 1 ]; then
  echo "-- for finding out why (umask $(umask), sudo umask $(sudo sh -c umask))"
  sudo ls -ldn / /opt /opt/musegadget /opt/musegadget/venv /opt/musegadget/venv/bin /opt/musegadget/venv/lib 2>&1 | sed 's/^/  /'
  sudo getfacl -p /opt /opt/musegadget /opt/musegadget/venv/bin 2>&1 | sed 's/^/  /' | head -40
  sudo find /opt/musegadget ! -type l \( ! -uid 0 -o -perm /022 \) 2>/dev/null | head -12 | sed 's/^/  unsafe: /'
  sudo ls -ln /opt/musegadget/venv/bin 2>&1 | head -12 | sed 's/^/  /'
fi
if [ "$set_up" = 1 ]; then
  check "musegadget is installed" test -x /opt/musegadget/venv/bin/musegadget
  status="$(sudo /usr/lib/osone-muse/osone-muse-status)"; echo "status: $status"
  echo "$status" | python3 -c 'import json,re,sys; s=json.load(sys.stdin); assert s["set_up"] and s["token"] and not s["paired"] and re.fullmatch(r"[0-9a-f]{8,12}", s["token_hint"]) and s["ble_name"].startswith("MuseGadget"), s' && ok "status: set up, token stored, not paired, device name and a short fingerprint" || bad "status is not as expected"
  [ "$(cat /var/lib/osone-muse/status.json 2>/dev/null)" = "$status" ] && ok "the state is also left where OSone can read it without root" || bad "the state was not left for OSone"
  check "the token file is readable by root only" bash -c '[ "$(sudo stat -c %a:%U /var/lib/musegadget/sdk_token)" = "600:root" ]'
  if grep -rqs "$token" "/home/$me/.osone" /etc/musegadget /usr/share/osone-muse /tmp/muse-setup.log 2>/dev/null; then bad "the token was written somewhere else too"; else ok "the token is nowhere but in root's state folder"; fi
  [ "$(systemctl is-enabled musegadget.service 2>/dev/null)" = disabled ] && ok "the service does not start with the computer" || bad "the service is enabled at boot: $(systemctl is-enabled musegadget.service 2>&1)"
  unit="$(systemctl cat musegadget.service 2>/dev/null)"
  echo "$unit" | grep -E "^(User|Group|ExecStart)=" || true
  id -nG "$me" | tr ' ' '\n' | grep -qx osone-muse && ok "the person was put into the group osone-muse" || bad "the person is not in the group osone-muse"
  sudo systemctl restart musegadget.service; sleep 4
  systemctl is-active --quiet musegadget.service && ok "the service runs (unpaired)" || note "the service does not stay up unpaired: $(systemctl is-active musegadget.service)"
  sudo journalctl -u musegadget --no-pager -n 25 2>/dev/null | sed -e 's/^/  journal: /' | tail -25
  sudo journalctl -u musegadget --no-pager 2>/dev/null | grep -q "osone.notice" && ok "the service found OSone's two commands" || note "the journal does not name OSone's commands (it may list them only once paired)"
  echo "-- a question without pairing"
  sg osone-muse -c "/usr/local/bin/musegadget send-user-msg --session-id 11111111-2222-3333-4444-555555555555 --wait 5 -" <<<"Hallo" >/tmp/muse-ask.out 2>/tmp/muse-ask.err; echo "exit $?"; cat /tmp/muse-ask.out /tmp/muse-ask.err | head -5
  grep -q "not connected to the Muse" /tmp/muse-ask.err && ok "the person reaches the service through sg; it answers that it is not connected to Muse" || bad "the service did not answer the person as expected"
  echo "-- what the account osone-muse can reach"
  if sudo -u osone-muse test -r "/home/$me/.osone" 2>/dev/null || sudo -u osone-muse ls "/home/$me" >/dev/null 2>&1; then note "on this test computer /home/$me is open to other accounts ($(stat -c %a "/home/$me")); on Ubuntu Desktop it is 750"; else ok "osone-muse cannot read the person's home folder"; fi
  echo '{"tab":"wetter"}' | sudo -u osone-muse /usr/lib/osone-muse/osone-muse-command tab && ls /var/lib/osone-muse/inbox | grep -q . && ok "a request of Muse lands in the inbox" || bad "the command could not leave a request"
  cat /var/lib/osone-muse/inbox/*.json >/dev/null 2>&1 && ok "OSone (the person) can read the inbox" || bad "the person cannot read the inbox"
  echo '{"tab":"einstellungen"}' | sudo -u osone-muse /usr/lib/osone-muse/osone-muse-command tab >/dev/null 2>&1 && bad "a tab that does not exist was accepted" || ok "a request for anything else is refused"
  echo "== remove Muse again (helper)"
  sudo PKEXEC_UID="$(id -u)" /usr/lib/osone-muse/osone-muse-helper remove 2>&1 | sed -e 's/\x1b\[[0-9;]*[A-Za-z]//g' | tail -6
  if [ -e /opt/musegadget ] || [ -e /var/lib/musegadget ] || [ -e /etc/systemd/system/musegadget.service ]; then bad "the helper left something of musegadget behind"; else ok "service, files, pairing state and token are gone"; fi
  id -nG "$me" | tr ' ' '\n' | grep -qx osone-muse && bad "the person is still in the group" || ok "the person is out of the group again"
fi

echo "== remove the package"
sudo DEBIAN_FRONTEND=noninteractive apt-get purge -y -qq osone-muse >/tmp/muse-purge.log 2>&1 && ok "apt removes osone-muse" || { bad "apt purge"; tail -10 /tmp/muse-purge.log; }
id osone-muse >/dev/null 2>&1 && bad "the account osone-muse is still there" || ok "the account osone-muse is gone"
if [ -e /var/lib/osone-muse ] || [ -e /usr/share/osone-muse ] || [ -e /usr/lib/osone-muse ] || [ -e /opt/musegadget ]; then bad "files were left behind"; ls -d /var/lib/osone-muse /usr/share/osone-muse /usr/lib/osone-muse /opt/musegadget 2>/dev/null; else ok "nothing of the package is left"; fi

echo
if [ "$fails" -gt 0 ]; then echo "$fails check(s) failed"; exit 1; fi
echo "all checks passed"
