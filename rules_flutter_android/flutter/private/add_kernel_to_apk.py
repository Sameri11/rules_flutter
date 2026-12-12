"""Copy an APK and append the Flutter JIT kernel to it, stored uncompressed.

The entry takes its timestamp from the APK's first entry and zipfile's fixed
permissions, not the kernel file's, so the result depends only on the inputs.
"""

import shutil
import sys
import zipfile

_ENTRY = "assets/flutter_assets/kernel_blob.bin"


def main(apk_in, kernel, apk_out):
    shutil.copyfile(apk_in, apk_out)
    with zipfile.ZipFile(apk_out, "a") as apk:
        if _ENTRY in apk.NameToInfo:
            sys.exit("{} already contains {}".format(apk_in, _ENTRY))
        info = zipfile.ZipInfo(_ENTRY, date_time=apk.infolist()[0].date_time)
        info.compress_type = zipfile.ZIP_STORED
        info.create_system = 0
        with open(kernel, "rb") as source, apk.open(info, "w") as target:
            shutil.copyfileobj(source, target, 1 << 20)


if __name__ == "__main__":
    main(*sys.argv[1:])
