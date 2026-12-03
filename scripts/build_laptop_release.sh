#!/usr/bin/env bash
# Build the committed checkout and package the locally installed RTX runtime.
set -euo pipefail
cd "$(dirname "$0")/.."
rev=$(git rev-parse --short HEAD)
out=${1:-dist/laptop-$rev}
mkdir -p "$out"
out=$(realpath "$out")
cache=${FRAME_FORGE_LOCAL_DIR:-$PWD/local}/nvidia
for component in arsdk vfxsdk models python312/tensorrt_bindings; do
    [[ -d "$cache/$component" ]] || { echo "Missing RTX component: $cache/$component" >&2; exit 1; }
done
work=$(mktemp -d "$out/.build-XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/src"
git archive HEAD | tar -x -C "$work/src"
git archive --format=zip --prefix=frame-forge/ -o "$work/frame-forge.zip" HEAD
base=frame-forge:laptop-base-$rev
rtx=frame-forge:laptop-rtx-$rev
docker build -t "$base" -f "$work/src/docker/Dockerfile" "$work/src"
# The GUI container is ephemeral. Its downloaded runtime lives in a bind mount.
# Send only SDK/runtime directories, never host config or credentials.
printf 'FROM %s\nCOPY . /state/nvidia/\n' "$base" > "$work/Dockerfile"
tar -cf - -C "$work" Dockerfile -C "$cache" arsdk vfxsdk models python312 |
    docker build -t "$rtx" -
for variant in base rtx; do
    dir="$work/$variant"
    mkdir -p "$dir/docker"
    tag=frame-forge:laptop-$variant-$rev
    docker save -o "$dir/image.tar" "$tag"
    cp "$work/src/docker/run.sh" "$dir/docker/"
    cat > "$dir/start.sh" <<START
#!/usr/bin/env bash
set -euo pipefail
cd "\$(dirname "\$0")"
docker load -i image.tar
export FRAME_FORGE_IMAGE='$tag' FRAME_FORGE_LAPTOP_VARIANT='$variant' FRAME_FORGE_BUILD_LOCAL=0
exec bash docker/run.sh "\$@"
START
    chmod +x "$dir/start.sh"
done
for variant in base rtx; do
    mkdir -p "$out/$variant/docker"
    for file in docker/run.sh image.tar start.sh; do
        mv -f "$work/$variant/$file" "$out/$variant/$file"
    done
done
mv -f "$work/frame-forge.zip" "$out/"
echo "Laptop packages: $out"
