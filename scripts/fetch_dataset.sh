#!/usr/bin/env bash
# Downloads TrashNet (Thung & Yang, 2016; 2,527 photos, 6 classes) into data/trashnet
set -e; mkdir -p data && cd data
curl -L -o trashnet.zip https://raw.githubusercontent.com/garythung/trashnet/master/data/dataset-resized.zip
unzip -q trashnet.zip && rm -rf trashnet && mv dataset-resized trashnet && rm trashnet.zip && echo "done: data/trashnet"
