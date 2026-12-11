"""exe 빌드용 시작 파일. (PyInstaller는 패키지 안 모듈이 아닌 스크립트를 시작점으로 받는다)"""

import sys

from app.main import main

if __name__ == "__main__":
    sys.exit(main())
