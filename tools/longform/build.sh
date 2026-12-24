set -e; cd /home/claude/z; S=$SECONDS
python3 edit.py; python3 ass.py; python3 snd.py & python3 shots.py | tail -1; wait
python3 text.py; echo "TOTAL $((SECONDS-S))s"
