set -e
g++ -O3 -std=c++17 v7/spec.cpp -o .local/v7-spec $(pkg-config --cflags --libs opencv4)
python3 v7/spec.py
