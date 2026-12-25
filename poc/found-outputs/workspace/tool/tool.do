# Which objects there are is only known once objects.txt is built.
redo-ifchange objects.txt
redo-ifchange $(cat objects.txt)
echo "$1 links:"
cat $(cat objects.txt)
