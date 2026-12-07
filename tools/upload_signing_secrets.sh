#!/bin/bash
# Puts the Developer ID certificates and the notarisation login into this repository's GitHub
# secrets, straight from your Mac's keychain to GitHub: nothing is shown, pasted or sent anywhere
# else, and nothing is left on disk.
#
#     bash tools/upload_signing_secrets.sh            (from a clone of nvda-mac)
#
# Needs: the "Developer ID Application" certificate in your login keychain (Xcode > Settings >
# Accounts > Manage Certificates > + > Developer ID Application; "Developer ID Installer" too if the
# .pkg should be signed) and the GitHub command line tool, logged in (brew install gh; gh auth login).
# macOS asks for your login keychain password and to allow the export: allow it.
set -euo pipefail
repo=${REPO:-vytska69/nvda-mac}

command -v gh >/dev/null || { echo "Install the GitHub command line tool first: brew install gh, then gh auth login"; exit 1; }
gh auth status >/dev/null 2>&1 || gh auth login

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
chmod 700 "$work"
export_password=$(uuidgen)

echo "Exporting the certificates from your login keychain (macOS asks you to allow it)..."
security export -k "$HOME/Library/Keychains/login.keychain-db" -t identities -f pkcs12 \
  -P "$export_password" -o "$work/all.p12"
openssl pkcs12 -in "$work/all.p12" -passin "pass:$export_password" -nodes -out "$work/all.pem" 2>/dev/null

# Splits the export into one file per certificate and key, named by the key ID that pairs them.
awk -v dir="$work" '
  /^Bag Attributes/ { id = ""; name = "" }
  /localKeyID:/ { sub(/.*localKeyID: */, ""); gsub(/ /, ""); id = $0 }
  /friendlyName:/ { sub(/.*friendlyName: */, ""); name = $0 }
  /-----BEGIN CERTIFICATE-----/ { out = dir "/cert-" id ".pem"; if (id != "") print name > (dir "/name-" id) }
  /-----BEGIN (RSA |EC )?PRIVATE KEY-----/ { out = dir "/key-" id ".pem" }
  out != "" { print > out }
  /-----END/ { out = "" }
' "$work/all.pem"

find_id() {   # the key ID of the identity whose name starts with $1
  for f in "$work"/name-*; do
    [ -e "$f" ] || continue
    if grep -q "^$1" "$f" && [ -e "$work/key-${f##*/name-}.pem" ]; then echo "${f##*/name-}"; return; fi
  done
}
pack() {      # a .p12 of one identity, base64
  openssl pkcs12 -export -inkey "$work/key-$1.pem" -in "$work/cert-$1.pem" -out "$work/$1.p12" \
    -passout "pass:$2" 2>/dev/null
  base64 -i "$work/$1.p12"
}

app_id=$(find_id "Developer ID Application")
if [ -z "$app_id" ]; then
  echo "No \"Developer ID Application\" certificate with its private key in your login keychain."
  echo "Make one: Xcode > Settings > Accounts > Manage Certificates > + > Developer ID Application."
  exit 1
fi
app_name=$(cat "$work/name-$app_id")
team_id=$(echo "$app_name" | sed -n 's/.*(\([A-Z0-9]\{10\}\)).*/\1/p')
echo "Found: $app_name"
password=$(uuidgen)
pack "$app_id" "$password" | gh secret set MACOS_CERTIFICATE -R "$repo"
printf '%s' "$password" | gh secret set MACOS_CERTIFICATE_PASSWORD -R "$repo"
[ -n "$team_id" ] && printf '%s' "$team_id" | gh secret set APPLE_TEAM_ID -R "$repo"

installer_id=$(find_id "Developer ID Installer")
if [ -n "$installer_id" ]; then
  echo "Found: $(cat "$work/name-$installer_id")"
  password=$(uuidgen)
  pack "$installer_id" "$password" | gh secret set MACOS_INSTALLER_CERTIFICATE -R "$repo"
  printf '%s' "$password" | gh secret set MACOS_INSTALLER_CERTIFICATE_PASSWORD -R "$repo"
else
  echo "No \"Developer ID Installer\" certificate: the .pkg stays unsigned (the .dmg is enough)."
fi

echo
echo "Notarisation: your Apple ID and an app-specific password"
echo "(make one at account.apple.com > Sign-In and Security > App-Specific Passwords)."
read -r -p "Apple ID (email): " apple_id
read -r -s -p "App-specific password (not shown): " app_password; echo
printf '%s' "$apple_id" | gh secret set APPLE_ID -R "$repo"
printf '%s' "$app_password" | gh secret set APPLE_APP_PASSWORD -R "$repo"

echo
echo "Done: the secrets are in $repo (Team ID ${team_id:-unknown})."
read -r -p "Build and publish a signed, notarised installer now? [y/N] " answer
if [ "$answer" = y ] || [ "$answer" = Y ]; then
  gh workflow run release.yml -R "$repo" && echo "Started: github.com/$repo/actions"
fi
