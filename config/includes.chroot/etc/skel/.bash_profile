# Start the Keystone desktop automatically on the first console
if [ -f ~/.bashrc ]; then . ~/.bashrc; fi

if [ -z "$DISPLAY" ] && [ "$(tty)" = "/dev/tty1" ]; then
  exec startx -- -nolisten tcp vt1 >/tmp/keystone-x.log 2>&1
fi
