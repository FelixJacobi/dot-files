: "${TERM:=dumb}"
. ~/.profile

# SSH logins with keys never hand the password to pam_gnome_keyring, so the
# login keyring stays locked. Offer to unlock it on interactive SSH logins,
# only on GNOME hosts (dot-files are used on headless servers too). The lock
# check must not D-Bus-activate a keyring daemon that is not running.
if [[ -n ${SSH_TTY-} && -o interactive && -x ~/bin/keyring-unlock ]] && \
   (( $+commands[gnome-shell] && $+commands[gnome-keyring-daemon] && $+commands[busctl] )) && \
   busctl --user --auto-start=no get-property org.freedesktop.secrets \
     /org/freedesktop/secrets/collection/login \
     org.freedesktop.Secret.Collection Locked 2>/dev/null | grep -q true; then
  ~/bin/keyring-unlock
fi
