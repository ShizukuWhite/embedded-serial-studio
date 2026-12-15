from datetime import datetime
from pathlib import Path
import time
import re
from PySide6.QtWidgets import QDialog,QFormLayout,QCheckBox,QComboBox,QSpinBox,QPushButton,QDialogButtonBox,QMessageBox


def policy(settings):
    opts = getattr(settings, 'log_policy', {})
    size = opts.get('size',100)
    days = opts.get('days',30)
    return dict(size=size if size in (0,50,100,250) else 100,
                dated=opts.get('dated') is True, raw=opts.get('raw') is True,
                days=days if type(days) is int and 1<=days<=3650 else 30)


def session_path(root, settings):
    opts = policy(settings)
    now = datetime.now()
    if opts['dated']:
        root = root / now.strftime('%Y-%m-%d')
    return root / (now.strftime('session_%Y%m%d_%H%M%S')+('.jsonl' if opts['raw'] else '.txt'))


def expired(root, days, active):
    cutoff = time.time()-86400*days
    if root.is_symlink() or root.is_junction():
        return []
    found = []
    for p in [*root.glob('session_*'),*root.glob('????-??-??/session_*')]:
        if not re.fullmatch(r'session_\d{8}_\d{6}(\.part\d+)?\.(txt|jsonl)',p.name):
            continue
        if p.parent.is_symlink() or p.parent.is_junction() or p.is_symlink():
            continue
        if p.is_file() and p.stat().st_mtime < cutoff and p not in active:
            found.append(p)
    return found


def configure(window):
    tr = window.translator.text
    opts = policy(window.settings)
    dialog = QDialog(window)
    dialog.setWindowTitle(tr('Log settings'))
    form = QFormLayout(dialog)
    raw = QCheckBox('JSONL · raw_hex')
    raw.setChecked(opts['raw'])
    dated = QCheckBox(tr('Group by date'))
    dated.setChecked(opts['dated'])
    sizes = QComboBox()
    for size in (0,50,100,250):
        sizes.addItem(f'{size} MiB' if size else tr('Unlimited'),size)
    sizes.setCurrentIndex(sizes.findData(opts['size']))
    days = QSpinBox()
    days.setRange(1,3650)
    days.setValue(opts['days'])
    form.addRow(tr('Next log file'),sizes)
    form.addRow(tr('Automatic logs'),raw)
    form.addRow('',dated)
    form.addRow(tr('Keep days'),days)
    clean = QPushButton(tr('Review old logs…'))
    def review():
        root = window.config_manager.config_dir/'logs'
        try:
            files = expired(root,days.value(),[window.logger.path,window.logger.volume_info[0]])
            box = QMessageBox(dialog)
            box.setWindowTitle(tr('Review old logs…'))
            if not files:
                QMessageBox.information(dialog,tr('Log settings'),tr('No expired logs'))
                return
            box.setText(tr('Permanently delete {count} old session logs?',count=len(files)))
            box.setInformativeText(str(root))
            box.setDetailedText('\n'.join(map(str,files)))
            box.setStandardButtons(QMessageBox.Yes|QMessageBox.Cancel)
            box.setDefaultButton(QMessageBox.Cancel)
            if box.exec()==QMessageBox.Yes:
                current = set(expired(root,days.value(),[window.logger.path,window.logger.volume_info[0]]))
                for p in files:
                    if p in current:
                        p.unlink()
        except OSError as exc:
            QMessageBox.warning(dialog,tr('Log settings'),str(exc))
    clean.clicked.connect(review)
    form.addRow(clean)
    buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    form.addRow(buttons)
    if dialog.exec():
        window.settings.log_policy=dict(size=sizes.currentData(),raw=raw.isChecked(),
            dated=dated.isChecked(),days=days.value())
        window.logger.volume_limit=sizes.currentData()*1048576

