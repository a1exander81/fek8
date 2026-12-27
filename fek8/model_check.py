"""SHA-256 checksums of every model fek8 downloads, and the check that uses them.

A model file is checked when it is downloaded, before it is kept, so a file that was changed on the
server or on its way here is never used. The face detector (buffalo_l) is downloaded and unzipped by
insightface itself, so its files are checked once each start, before the first use.

Where the checksums come from (December 2026):
- Hugging Face files: the SHA-256 Hugging Face publishes for CountFloyd/deepfake at commit
  ee7d0fe0c284700192ff11e14ecdab5b40185204 (the download links are pinned to that commit).
- selfie_multiclass_256x256.onnx: the SHA-256 Hugging Face publishes for senty-au/selfie_multiclass_256x256-ONNX
  at commit 6db8421a7150ac20558f2c24675078eb3a1a04d0; its weights match Google's original .tflite file.
- DMDNet.pth and buffalo_l: GitHub publishes no checksum for these releases; these are the hashes of
  fresh copies downloaded from the GitHub release pages.

A new model needs its checksum added here, or its download is refused.
"""
import hashlib
import os

MODEL_SHA256 = {
    # Hugging Face: CountFloyd/deepfake
    'inswapper_128.onnx': 'e4a3f08c753cb72d04e10aa0f7dbe3deebbf39567d4ead6dce08e98aa49e16af',
    'reswapper_128.onnx': '744eaa30a6a3bdeb693c3c127b2c9ce6f2ea763f245b92ea71ea98b3a38b0fec',
    'reswapper_256.onnx': 'a87d3cbe281037133f1be765d14e164fe071e55fe2488887b789c39cc59cecd6',
    'GFPGANv1.4.onnx': '5060d6c8d84851bbb8da630bea59b56414b49923a2b9304fb08f72d4c98f0aeb',
    'GPEN-BFR-512.onnx': '0960f836488735444d508b588e44fb5dfd19c68fde9163ad7878aa24d1d5115e',
    'restoreformer_plus_plus.onnx': 'f4db5a89902b6a2d452446f5721245a6f7185f699b6aec7b77285adb4d504337',
    'xseg.onnx': '0b57328efcb839d85973164b617ceee9dfe6cfcb2c82e8a033bba9f4f09b27e5',
    'rd64-uni-refined.pth': 'a4956f9a7978a75630b08c9d6ec075b7c51cf43b4751b686e3a011d4012ddc9d',
    'CodeFormerv0.1.onnx': '9aa48fc4b21224d85784c9a58885201284ec8e590b988126db2c07495b421d36',
    'deoldify_artistic.onnx': 'be026e17c47c85527b3084cacad352f7ca0e021c33aa827062c5997ebe72c61f',
    'deoldify_stable.onnx': '98d69dbecde018fe3d630a35ac850ac590b23e359c8349d8404b467bbfe4a0b9',
    'isnet-general-use.onnx': '60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a',
    'real_esrgan_x4.onnx': '4139cc1585d04851ccd41570b0f76e775c96e064ca292d5372b6031704dda0d3',
    'real_esrgan_x2.onnx': '28e6925e46301ba7a4cbfeaae41cefe043dd5941423094a3db8b176d837bf1dd',
    'lsdir_x4.onnx': '2c0073607ab48e91a56a180f6928597362fef9f0924cc91325aab8ce8cf1032c',
    # Hugging Face: senty-au/selfie_multiclass_256x256-ONNX (Live Cam hair, see fek8/hair.py)
    'selfie_multiclass_256x256.onnx': '35ec1ecd9ee7f85073c99c00020b7f6751b69506eeacf683bc8665f6117f85b0',
    # GitHub: csxmli2016/DMDNet release v1
    'DMDNet.pth': '70daeb4b1fd10f241043b587d892a941f2651d7322db02f06ff64b166537f65c',
    # GitHub: deepinsight/insightface release v0.7, buffalo_l.zip (80ffe37d…b0ca2f), unzipped
    'buffalo_l/1k3d68.onnx': 'df5c06b8a0c12e422b2ed8947b8869faa4105387f199c477af038aa01f9a45cc',
    'buffalo_l/2d106det.onnx': 'f001b856447c413801ef5c42091ed0cd516fcd21f2d6b79635b1e733a7109dbf',
    'buffalo_l/det_10g.onnx': '5838f7fe053675b1c7a08b633df49e7af5495cee0493c7dcf6697200b85b5b91',
    'buffalo_l/genderage.onnx': '4fde69b1c810857b88c64a335084f1c3fe8f01246c9a191b48c7bb756d6652fb',
    'buffalo_l/w600k_r50.onnx': '4c06341c33c2ca1f86781dab0e829f88ad5b64be9fba56e56bc9ebdefc619e43',
}


class ModelCheckError(Exception):
    """A model file isn't the file fek8 expects."""


def sha256_of(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def expected_sha256(name: str) -> str:
    """The checksum of the model called name; ModelCheckError if fek8 has none."""
    expected = MODEL_SHA256.get(name)
    if expected is None:
        raise ModelCheckError(f'fek8 has no checksum for the model {name}, so it won\'t use it. '
                              'Add its SHA-256 to fek8/model_check.py.')
    return expected


def verify(path: str, name: str) -> None:
    """Raise ModelCheckError unless the file at path is the model called name in MODEL_SHA256."""
    if sha256_of(path) != expected_sha256(name):
        raise ModelCheckError(f'The model {name} isn\'t the file fek8 expects (its checksum doesn\'t match), '
                              'so fek8 won\'t use it. It may have been damaged or changed on the way.')


_folders_checked = set()


def verify_folder(folder: str, prefix: str) -> None:
    """Check every model in a folder once per start; raise ModelCheckError for any unexpected file."""
    if folder in _folders_checked:
        return
    for file in sorted(os.listdir(folder)):
        if file.endswith('.onnx'):
            try:
                verify(os.path.join(folder, file), f'{prefix}/{file}')
            except ModelCheckError as e:
                raise ModelCheckError(f'{e} Delete the folder {folder} and start fek8 again to download it anew.') from None
    _folders_checked.add(folder)
