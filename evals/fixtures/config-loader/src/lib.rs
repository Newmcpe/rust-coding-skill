//! Seeded fixture — a config loader written the way an untrained agent writes Rust.
//!
//! It compiles and its tests pass, which is the point: most of the defects are
//! invisible to `cargo test` and only some are visible to clippy. See EXPECTED.md.

use std::collections::HashMap;
use std::fs;

pub struct Config {
    pub name: String,
    pub kind: String,
    pub port: u32,
    pub tls_cert: String,
    pub tls_key: String,
    pub is_tls: bool,
    pub retries: i32,
}

impl Config {
    pub fn new(path: &String) -> Config {
        let text = fs::read_to_string(path).unwrap();
        let map = parse(text.clone());

        let mut cfg = Config {
            name: String::new(),
            kind: String::new(),
            port: 0,
            tls_cert: String::new(),
            tls_key: String::new(),
            is_tls: false,
            retries: 3,
        };

        cfg.name = map.get("name").unwrap().clone();
        cfg.kind = map.get("kind").unwrap().clone();
        cfg.port = map.get("port").unwrap().parse::<u32>().unwrap();

        if map.contains_key("tls_cert") {
            cfg.is_tls = true;
            cfg.tls_cert = map.get("tls_cert").unwrap().clone();
            cfg.tls_key = map.get("tls_key").unwrap().clone();
        }

        cfg
    }

    pub fn get_name(&self) -> String {
        self.name.clone()
    }

    pub fn as_summary(&self) -> String {
        format!("{}:{}", self.name, self.port)
    }
}

fn parse(text: String) -> HashMap<String, String> {
    let mut map = HashMap::new();
    let lines: Vec<&str> = text.split("\n").collect();
    for i in 0..lines.len() {
        if lines[i].len() == 0 {
            continue;
        }
        let parts: Vec<&str> = lines[i].split("=").collect();
        if parts.len() == 2 {
            let key = parts[0].trim().to_string();
            let value = parts[1].trim().to_string();
            map.insert(key, value);
        }
    }
    map
}

pub fn ports_over(configs: &Vec<Config>, min: u32) -> Vec<u32> {
    let mut out = Vec::new();
    for i in 0..configs.len() {
        if configs[i].port > min {
            out.push(configs[i].port);
        }
    }
    out
}

pub fn count_by_kind(configs: &Vec<Config>) -> HashMap<String, i32> {
    let mut counts: HashMap<String, i32> = HashMap::new();
    for c in configs.iter() {
        if counts.contains_key(&c.kind) {
            let n = counts.get(&c.kind).unwrap().clone();
            counts.insert(c.kind.clone(), n + 1);
        } else {
            counts.insert(c.kind.clone(), 1);
        }
    }
    counts
}

pub fn write_backup(cfg: &Config, dir: &str) {
    let path = format!("{}/{}.bak", dir, cfg.name);
    let _ = fs::write(path, cfg.as_summary());
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sample() -> Vec<Config> {
        vec![
            Config {
                name: "a".to_string(),
                kind: "web".to_string(),
                port: 80,
                tls_cert: String::new(),
                tls_key: String::new(),
                is_tls: false,
                retries: 3,
            },
            Config {
                name: "b".to_string(),
                kind: "web".to_string(),
                port: 8443,
                tls_cert: "cert".to_string(),
                tls_key: "key".to_string(),
                is_tls: true,
                retries: 3,
            },
        ]
    }

    #[test]
    fn filters_ports() {
        assert_eq!(ports_over(&sample(), 100), vec![8443]);
    }

    #[test]
    fn counts_kinds() {
        assert_eq!(count_by_kind(&sample()).get("web"), Some(&2));
    }
}
