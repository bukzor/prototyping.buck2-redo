redo-ifchange commands
while read -r command; do
  redo-ifchange "$command.txt"
  echo "$command: $(wc -w < "$command.txt") words"
done < commands
