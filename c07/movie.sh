set -eo pipefail
g++ -O3 -ffast-math -fopenmp c07/render.cpp -o "$1/render"
"$1/render" < "$1/scene" | ffmpeg -loglevel error -y -f rawvideo -pixel_format rgb24 -video_size 2720x880 -framerate 20 -i - -vf "scale=1904:616:flags=lanczos,drawtext=text='C07   /   B     +X':x=22:y=576:fontsize=18:fontcolor=white,drawtext=text='45 deg':x=500:y=576:fontsize=18:fontcolor=white,drawtext=text='Side   /   +Z':x=976:y=576:fontsize=18:fontcolor=white,drawtext=text='135 deg    /    diagnostic':x=1452:y=576:fontsize=18:fontcolor=white" -pix_fmt yuv420p -c:v libx264 -crf 17 -movflags +faststart "$1/c07.mp4"
