import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from v87.kiss_score import score
if __name__=='__main__':
    score(extended=False)
