"""Modern dark-slate desktop stylesheet for Zhidu TTS."""

APP_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #0F172A;
    color: #E2E8F0;
    font-family: "Microsoft YaHei UI", "PingFang SC", "Segoe UI", sans-serif;
    font-size: 13px;
}

QFrame#HeaderCard, QFrame#MetricCard, QFrame#BottomBar {
    background-color: #1E293B;
    border: 1px solid #334155;
    border-radius: 10px;
}

QLabel#AppTitle {
    font-size: 19px;
    font-weight: 700;
    color: #F8FAFC;
}

QLabel#AppSubtitle {
    font-size: 12px;
    color: #94A3B8;
}

QLabel#MetricTitle {
    font-size: 11px;
    color: #94A3B8;
}

QLabel#MetricValue {
    font-size: 16px;
    font-weight: 700;
    color: #38BDF8;
}

QPlainTextEdit {
    background-color: #111827;
    color: #F1F5F9;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 10px;
    font-size: 14px;
    line-height: 1.6;
}

QTableWidget {
    background-color: #111827;
    alternate-background-color: #162033;
    color: #E2E8F0;
    gridline-color: #1E293B;
    border: 1px solid #334155;
    border-radius: 8px;
    selection-background-color: #1D4ED8;
    selection-color: #FFFFFF;
}

QHeaderView::section {
    background-color: #1E293B;
    color: #CBD5E1;
    padding: 6px 8px;
    border: none;
    border-bottom: 1px solid #334155;
    font-weight: 600;
}

QTabWidget::pane {
    border: 1px solid #334155;
    border-radius: 8px;
    background-color: #0F172A;
    top: -1px;
}

QTabBar::tab {
    background-color: #1E293B;
    color: #94A3B8;
    padding: 8px 16px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
}

QTabBar::tab:selected {
    background-color: #2563EB;
    color: #FFFFFF;
    font-weight: 600;
}

QPushButton {
    background-color: #1E293B;
    color: #E2E8F0;
    border: 1px solid #475569;
    border-radius: 6px;
    padding: 7px 14px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #334155;
    border-color: #64748B;
}

QPushButton:disabled {
    background-color: #1E293B;
    color: #64748B;
    border-color: #334155;
}

QPushButton#PrimaryButton {
    background-color: #2563EB;
    color: #FFFFFF;
    border: 1px solid #3B82F6;
    font-weight: 600;
}

QPushButton#PrimaryButton:hover {
    background-color: #1D4ED8;
}

QPushButton#SuccessButton {
    background-color: #059669;
    color: #FFFFFF;
    border: 1px solid #10B981;
    font-weight: 600;
}

QPushButton#SuccessButton:hover {
    background-color: #047857;
}

QComboBox, QSpinBox {
    background-color: #0F172A;
    color: #F8FAFC;
    border: 1px solid #475569;
    border-radius: 6px;
    padding: 4px 8px;
}

QProgressBar {
    background-color: #0F172A;
    border: 1px solid #334155;
    border-radius: 6px;
    text-align: center;
    color: #E2E8F0;
    height: 18px;
}

QProgressBar::chunk {
    background-color: #2563EB;
    border-radius: 5px;
}

QStatusBar {
    background-color: #0B1120;
    color: #94A3B8;
    border-top: 1px solid #1E293B;
}
"""
