import os
from pathlib import Path
from memory import Memory, MODEL
root=Path(os.environ.get('LOCALAPPDATA',str(Path.home()/'.local'/'share')))/'MarsDesktopCat'
from fastembed import TextEmbedding
encoder=TextEmbedding(model_name=MODEL,cache_dir=str(root/'models'),threads=2)
print('Embedding dimensions:',len(next(encoder.embed(['Марс читает книгу.']))))
