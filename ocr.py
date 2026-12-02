"""Local OCR engine selection and inference; no translation or UI dependencies."""
import gc
import os

from settings import resource_path

def make_engine(mode='Auto'):
    import onnxruntime as ort
    from rapidocr import RapidOCR
    models = resource_path('models')
    if not models.is_dir():
        raise ValueError('Thiếu mô hình OCR. Chạy prepare_models.py trước khi dùng.')
    params = {
        'Global.log_level': 'error', 'Global.max_side_len': 1280,
        'EngineConfig.onnxruntime.intra_op_num_threads': max(1, os.cpu_count() or 1),
        'EngineConfig.onnxruntime.inter_op_num_threads': 1,
        'EngineConfig.onnxruntime.enable_cpu_mem_arena': False,
        'Det.model_path': str(models / 'det.onnx'),
        'Cls.model_path': str(models / 'cls.onnx'),
        'Rec.model_path': str(models / 'rec.onnx'),
        'Rec.rec_batch_num': 1,
    }
    gpu = mode != 'CPU' and 'DmlExecutionProvider' in ort.get_available_providers()
    if gpu:
        params['EngineConfig.onnxruntime.use_dml'] = True
    try:
        engine = RapidOCR(params=params)
        # RapidOCR 3.10 loads sessions lazily; initialize before reporting the device.
        engine._load_det_model()
        engine._load_cls_model()
        engine._load_rec_model()
        sessions = [engine.text_det.session.session, engine.text_rec.session.session]
        actual_gpu = all(s.get_providers()[0] == 'DmlExecutionProvider' for s in sessions)
        return engine, ('GPU · DirectML' if actual_gpu else 'CPU')
    except Exception:
        if not gpu:
            raise
        params['EngineConfig.onnxruntime.use_dml'] = False
        return RapidOCR(params=params), 'CPU · GPU không khả dụng'



class OCR:
    def __init__(self, mode='Auto'):
        self.engine, self.device = make_engine(mode)

    def read(self, image):
        try:
            result = self.engine(image)
        except Exception:
            self.engine = None
            gc.collect()
            self.engine, self.device = make_engine('CPU')
            self.device += ' · fallback'
            result = self.engine(image)
        text = '\n'.join(result.txts or [])
        del result
        return text
