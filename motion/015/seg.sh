cd /home/claude/OpenMontage/remotion-composer; P=/home/claude/OpenMontage/projects/dirty-harry; S=/tmp/v7/seg; mkdir -p $S projects/dirty-harry; cp $P/index.tsx $P/tl.ts $P/fonts.ts projects/dirty-harry/
[ -d $S/bundle ] || npx remotion bundle projects/dirty-harry/index.tsx --public-dir=$P/public --out-dir=$S/bundle > $S/b.log 2>&1
N=$(python3 -c "
import json;s=open('$P/tl.ts').read();print(int(json.loads(s[s.index('=')+1:s.index(';export')])['total']*30))")
echo $N > $S/N; a=0; i=0
while [ $a -lt $N ]; do e=$((a+644)); [ $e -ge $((N-1)) ] && e=$((N-1)); f=$(printf %02d $i)
 for t in 1 2 3; do [ -s $S/$f.mp4 ] && break; npx remotion render $S/bundle WW $S/$f.tmp.mp4 --frames=$a-$e --muted --crf=18 --concurrency=2 --browser-executable=/usr/bin/google-chrome > $S/$f.log 2>&1 && mv $S/$f.tmp.mp4 $S/$f.mp4; done
 echo "$f $a-$e $(date +%T)" >> $S/prog; a=$((e+1)); i=$((i+1)); done; echo ALL >> $S/prog
