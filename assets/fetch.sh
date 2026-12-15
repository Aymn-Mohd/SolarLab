#!/bin/bash
set -eu
cd "$(dirname "$0")"
file=qwantani_noon_puresky_2k.exr
if [[ ! -f $file ]]; then
 curl --retry 2 -fsSL "https://dl.polyhaven.org/file/ph-assets/HDRIs/exr/2k/$file" -o "$file.part"
 echo "b972a2c173d971e02bec0d7dd26a60b1  $file.part" | md5sum -c -
 mv "$file.part" "$file"
fi
echo "b972a2c173d971e02bec0d7dd26a60b1  $file" | md5sum -c -
