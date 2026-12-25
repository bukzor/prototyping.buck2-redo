# A built source file, which glob() could not find.
redo-ifchange names.txt
echo '#include "gen.h"'
sed 's/.*/int &() { return 0; }/' names.txt
