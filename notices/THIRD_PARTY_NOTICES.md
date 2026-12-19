# Third-party notices

Gaze Items is built from software and a model file that other people made and gave away.
Their licences allow this app to be given away with them; each asks that its notice travels
with the app, and this folder is that notice. In the downloaded app it is the `notices` folder.

## The object detector's model file

- **YOLOX** object detector, as converted for OpenCV by the OpenCV Zoo
  (`object_detection_yolox_2022nov.onnx`, from https://github.com/opencv/opencv_zoo,
  folder `models/object_detection_yolox`). The OpenCV Zoo states that every file in that
  folder is licensed under the **Apache License 2.0**. The full text is `APACHE-2.0.txt` here.
- The file is included unchanged. Gaze Items checks its fingerprint (SHA-256) before using it.
- The model was trained on the COCO dataset (https://cocodataset.org), whose annotations
  are licensed CC BY 4.0.

## Libraries inside the app

The full licence texts of the libraries, copied from the packages the app was built with, are in
`libraries/<package>/`. The ones with parts under other terms (OpenCV's wheel includes FFmpeg,
under the GNU Lesser General Public License 2.1, as separate files next to the program) list
those parts in their own licence files.

| Library | Used for | Licence |
|---|---|---|
| OpenCV (opencv-python-headless) | reading video, finding features, drawing | Apache 2.0 for OpenCV; MIT for the packaging; the libraries it carries (FFmpeg and others) under their own licences, listed in `libraries/opencv-python-headless/` |
| NumPy | arrays | BSD 3-Clause and others, listed in `libraries/numpy/` |
| Pillow | pictures in windows | MIT-CMU, with the libraries it carries listed in `libraries/pillow/` |
| Python | the language | Python Software Foundation Licence; text in `libraries/python/` |
| Tcl/Tk | the window toolkit | Tcl/Tk licence (BSD-style); text, with its copyright notice, in `libraries/tcl-tk/` |
| OpenSSL (inside Python's ssl module) | secure download of the model | Apache 2.0; text in `APACHE-2.0.txt` here |
| PyInstaller | packaging the app | GPL 2 with an exception that lets the apps it makes be given away under any terms |

The FFmpeg libraries in OpenCV's package are kept as their own files inside the app, so they can
be replaced by a different build of the same libraries.
