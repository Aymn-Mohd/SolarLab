from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from v87.thermal import scene, detect, paired, local, study
if __name__=='__main__':
    study(Path('data/v85/ir'),extended=True)
