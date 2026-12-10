# Project Specification: SiliconMind

## Overview
SiliconMind is a lightweight, standalone Windows diagnostic application. It provides deep system diagnostics without requiring an LLM, API keys, internet connection, or a dedicated GPU.

## Core Principles
- **Standalone:** No external dependencies for core functionality.
- **Lightweight:** Minimal resource footprint on the host system.
- **Explainable:** All results must be backed by evidence and clear logic.
- **Offline:** Works entirely without internet connectivity.

## Key Features
- **Isolation Forest Anomaly Detection:** Identify unusual hardware or software behavior.
- **Statistical Performance Analysis:** Track and analyze trends in CPU, Memory, GPU, and Disk usage.
- **Rule-Based Expert Diagnostic Engine:** Apply a knowledge base of rules to identify known issues.
- **Hardware Telemetry & Event Log Correlation:** Correlate real-time metrics (psutil, pynvml) with Windows Event Logs (win32evtlog).
- **Knowledge-Based Troubleshooting:** Provide actionable recommendations based on specific diagnostic findings.
- **Evidence-Based Root Cause Ranking:** Rank possible causes based on the strength of supporting evidence.
- **Explainable ML Results:** Ensure that anomaly detection results are transparent and understandable.

## UI / UX
- **Intelligent Diagnostic Center:** A central dashboard replacing the previous AI chat interface.
- **Issue Display:** Shows detected issues with supporting evidence.
- **Cause Analysis:** Displays possible causes and recommended solutions.
- **Real-time Monitoring:** Visual representation of hardware status.

## Technical Stack
- **Backend:** FastAPI, Python 3.12+
- **Frontend:** React
- **Database:** SQLite
- **Monitoring Libraries:** `psutil`, `pynvml`, `pywin32`
- **Anomaly Detection:** Scikit-learn (Isolation Forest)
- **Logging:** Windows Event Log API
