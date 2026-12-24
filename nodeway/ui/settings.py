"""Preferences belong to the local desktop session, never to a shared workflow."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QLineEdit, QSlider, QSpinBox, QTabWidget

from ..providers import Connection
from .theme import ACCENTS
from .widgets import Sheet, box, btn, combo, divider, explain, glyph, lbl, put, row, warn


class Settings(Sheet):
    def __init__(self, win, providers=False):
        super().__init__(win, 'NodeWay settings', 'settings', 620, 708)
        self.win = win
        cfg = win.cfg
        self.values = {}
        tabs = QTabWidget()
        put(self.form, tabs)
        appearance, ui = box('', (4, 17, 4, 5), 12)
        account, api = box('', (4, 17, 4, 5), 12)
        sound, audio = box('', (4, 17, 4, 5), 12)
        for title, pane in [('Interface', appearance), ('Providers', account), ('Sound', sound)]:
            tabs.addTab(pane, title)
        tabs.setCurrentIndex(1 if providers else 0)

        def check(layout, key, caption, description):
            b = QCheckBox(caption)
            b.setChecked(cfg[key])
            explain(b, description)
            self.values[key] = b.isChecked
            put(layout, b)
            return b

        def choice(layout, key, title, items):
            pick = combo(items, cfg[key])
            self.values[key] = pick.currentText
            put(layout, row(lbl(title), None, pick))
            return pick

        put(ui, lbl('WORKSPACE', 'kicker'))
        accent = choice(ui, 'accent', 'Accent colour', ACCENTS)
        swatch = lbl('     ')
        swatch.setFixedSize(36, 15)
        size = QSpinBox()
        size.setRange(11, 17)
        size.setValue(cfg['fontSize'])
        size.setSuffix(' px')
        self.values['fontSize'] = size.value

        def update_swatch():
            swatch.setStyleSheet(f'background:{ACCENTS[accent.currentText()][0]};border-radius:6px')

        update_swatch()
        accent.currentTextChanged.connect(update_swatch)
        put(ui, row(lbl('Text size'), swatch, None, size))
        radial = choice(ui, 'radial', 'Radial menu selection', ['Click', 'Hover'])
        dwell = QSpinBox()
        dwell.setRange(160, 1400)
        dwell.setSingleStep(40)
        dwell.setValue(cfg['dwell'])
        dwell.setSuffix(' ms')
        dwell.setEnabled(radial.currentText() == 'Hover')
        radial.currentTextChanged.connect(lambda v: dwell.setEnabled(v == 'Hover'))
        self.values['dwell'] = dwell.value
        put(ui, row(lbl('Hover delay', 'dim'), None, dwell))
        check(ui, 'motion', 'Animate tabs, menus and notices', 'Turn off transitions to save resources.')
        check(ui, 'compact', 'Compact spacing', 'Use smaller control padding for laptop screens.')
        check(ui, 'grid', 'Show the editor grid', 'Display a subtle guide behind the graph.')
        check(
            ui,
            'autosave',
            'Recover my last workspace at startup',
            'Keeps a working copy in config/session.json. Library saves remain separate.',
        )
        put(ui, divider(), lbl('CHAT', 'kicker'))
        choice(ui, 'sendKey', 'Send a message with', ['Enter', 'Ctrl+Enter'])
        check(
            ui,
            'markdown',
            'Format Markdown in messages',
            'Show emphasis, headings and code as text. Embedded images and HTML are never loaded.',
        )
        check(
            ui,
            'wallpaper',
            'Show After Hours backdrop',
            'Turn off the city photograph for a neutral transcript.',
        )
        check(
            ui,
            'avatar',
            'Show character sidebar',
            'Show a portrait and quick card controls on wider screens.',
        )
        check(ui, 'actions', 'Show message actions', 'If disabled, right-click a message to open its menu.')
        put(ui, None)
        put(
            api,
            row(glyph('key'), lbl('OpenAI-compatible API', 'bold')),
            lbl(
                'Enter the HTTPS base, including the version path. NodeWay adds /chat/completions or /completions.',
                'small',
                True,
            ),
        )
        self.url = QLineEdit(cfg['url'])
        self.model = QLineEdit(cfg['model'])
        self.api = QLineEdit(win.ws.keys['api'])
        self.horde = QLineEdit(win.ws.keys['horde'])
        self.api.setPlaceholderText('Optional for public APIs')
        self.horde.setPlaceholderText('Empty = shared anonymous queue')
        for w in (self.api, self.horde):
            w.setEchoMode(QLineEdit.Password)
        for title, w in [('API base', self.url), ('Default model ID', self.model), ('API key', self.api)]:
            name = lbl(title)
            name.setFixedWidth(130)
            put(api, row(name, (w, 1)))
        put(
            api,
            divider(),
            row(glyph('image'), lbl('AI Horde', 'bold')),
            self.horde,
            lbl(
                'Both keys stay in memory only. The base and default model are saved locally. Workflows cannot change the base URL.',
                'small',
                True,
            ),
            divider(),
        )
        check(
            api,
            'rememberConsent',
            'Remember approved request paths until the app closes',
            'Only applies to the same workflow, provider, models and network steps in this session.',
        )
        put(
            api,
            lbl(
                'Provider requests may cost money. Connected messages, images or prompts leave your computer. Never include secrets or sensitive material.',
                'warning',
                True,
            ),
            None,
        )
        check(
            audio,
            'sounds',
            'Enable notification sounds',
            'Play subtle glass chimes when a task finishes, a reply arrives, a file saves or a task fails.',
        )
        self.volume = QSlider(Qt.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setValue(cfg['volume'])
        level = lbl(f'{cfg["volume"]}%', 'hint')
        self.volume.valueChanged.connect(lambda value: level.setText(f'{value}%'))
        self.values['volume'] = self.volume.value
        put(audio, row(lbl('Volume'), (self.volume, 1), level), divider(), lbl('PREVIEW A CUE', 'kicker'))
        for key, caption in [
            ('reply', 'New reply'),
            ('complete', 'Workflow complete'),
            ('save', 'Saved'),
            ('error', 'Task failed'),
        ]:
            put(
                audio,
                row(
                    lbl(caption),
                    None,
                    btn('Play', 'play', lambda k=key: win.cues.play(k, self.volume.value)),
                ),
            )
        put(
            audio,
            lbl(
                'Sounds are local stereo recordings. No audio service or network connection is needed.',
                'small',
                True,
            ),
            None,
        )
        self.actions('Save settings', accept=self.apply)

    def apply(self):
        url = self.url.text().strip().rstrip('/')
        model = self.model.text().strip()
        try:
            Connection(url, model).endpoint('/models')
        except ValueError as exc:
            warn(self, str(exc))
            return
        self.win.ws.keys = {'api': self.api.text().strip(), 'horde': self.horde.text().strip()}
        self.win.cfg.update({k: read() for k, read in self.values.items()})
        self.win.cfg.update(url=url, model=model)
        self.win.ws.save_settings()
        if not self.win.cfg['autosave']:
            self.win.ws.session_path.unlink(missing_ok=True)
        self.accept()
