//! Python 解释器定位：Windows 上常叫 `python`,Unix 上叫 `python3`,取先能跑起来的那个。

use std::process::Stdio;
use std::sync::OnceLock;

static BIN: OnceLock<String> = OnceLock::new();

/// 可用的 Python 命令名；都跑不起来时回退 `python3`,让报错指向明确的命令。
pub async fn bin() -> String {
    if let Some(bin) = BIN.get() {
        return bin.clone();
    }
    for candidate in ["python3", "python"] {
        if tokio::process::Command::new(candidate)
            .arg("--version")
            .stdin(Stdio::null())
            .output()
            .await
            .map(|output| output.status.success())
            .unwrap_or(false)
        {
            let _ = BIN.set(candidate.to_string());
            return candidate.to_string();
        }
    }
    "python3".to_string()
}
