# Этот файл - "обертка".
# Он нужен, чтобы в dispatcher.py можно было импортировать 'admin', как и остальные файлы (user, groups)
from .admins import router