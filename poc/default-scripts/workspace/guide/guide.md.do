redo-ifchange intro.md commands
sed 's/$/.txt/' commands | xargs redo-ifchange
cat intro.md
sed 's/$/.txt/' commands | xargs cat
