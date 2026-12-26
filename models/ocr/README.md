# 이미지 마스킹 OCR 모델

PaddlePaddle이 공개한 PP-OCRv5 모델의 추론 파일을 그대로 포함한다.

| 용도 | 모델 및 고정 리비전 |
| --- | --- |
| 텍스트 줄 탐지 | [PP-OCRv5_mobile_det](https://huggingface.co/PaddlePaddle/PP-OCRv5_mobile_det/tree/0d63e78e2b680928f6b1747d76a08db6e645efb7) |
| 한국어 텍스트 인식 | [korean_PP-OCRv5_mobile_rec](https://huggingface.co/PaddlePaddle/korean_PP-OCRv5_mobile_rec/tree/c02ecaf1f22bfd1c618cce154fd19185b47e663a) |

두 모델의 라이선스는 [Apache-2.0](LICENSE)이다. 각 디렉터리의 `inference.json`, `inference.pdiparams`, `inference.yml`을 함께 배포한다. 저장소 루트에서 `python scripts/prepare_image_masking_models.py`를 실행하면 고정 SHA-256과 대조한다. Python 의존성과 실행 절차는 [OCR 실행 가이드](../../docs/IMAGE_INTEGRATION.md)를 참조한다.
