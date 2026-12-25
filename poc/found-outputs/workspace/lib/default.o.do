# Compile $2.c, which may itself be built, and find out which headers it includes.
redo-ifchange "$2.c"
headers=$(sed -n 's/^#include "\(.*\)"/\1/p' "$2.c")
redo-ifchange $headers
echo "$1 is made of:"
cat "$2.c" $headers
