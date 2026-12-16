import sys
from .solve import solve

if __name__ == '__main__':
    if len(sys.argv) < 3:
        sys.exit('python -m wiring design.json out_dir')
    r = solve(sys.argv[1], sys.argv[2])
    sys.exit(0 if r.ok else 1)
