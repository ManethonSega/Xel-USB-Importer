# Build a separate administrator-facing binary; no Tk, TSK or job database.
from xel_desktop.native_authority import main
if __name__ == '__main__': main()
