# 🚀 Rust API Server with HTTPS (rustls)

This project demonstrates a secure Rust API server using **Actix Web** and **rustls** for HTTPS support. In development, it uses self-signed certificates. In production, it can be adapted to use [Let's Encrypt](https://letsencrypt.org/).

## 🔐 HTTPS via rustls

We used [`rustls`](https://crates.io/crates/rustls) — a modern TLS library — to serve all requests over HTTPS. Self-signed certs were generated for development.

---

## ✅ Completed Task: Integrate `rustls` for HTTPS

### 🔧 Steps Followed

1. **Added rustls dependencies in `Cargo.toml`**:

   ```toml
   [dependencies]
   actix-web = "4"
   rustls = "0.21"
   actix-web = { version = "4", features = ["rustls"] }
   ```

2. **Generated self-signed certificates:**

   - Command used:
     ```bash
     openssl req -x509 -nodes -newkey rsa:2048        -keyout key.pem -out cert.pem        -days 365 -subj "/CN=localhost"
     ```

   - Output files:
     - `cert.pem` (public certificate)
     - `key.pem` (private key)

3. **Integrated into `main.rs`:**

   - Imported TLS-related crates:
     ```rust
     use actix_web::{App, HttpServer};
     use actix_web::middleware::Logger;
     use actix_web::web;
     use actix_web::HttpResponse;
     use rustls::ServerConfig;
     use rustls_pemfile::{certs, pkcs8_private_keys};
     use std::fs::File;
     use std::io::BufReader;
     use std::sync::Arc;
     ```

   - Loaded certs and key from files:
     ```rust
     let cert_file = &mut BufReader::new(File::open("cert.pem")?);
     let key_file = &mut BufReader::new(File::open("key.pem")?);

     let cert_chain = certs(cert_file)?.into_iter().map(Certificate).collect();
     let mut keys = pkcs8_private_keys(key_file)?;
     let key = PrivateKey(keys.remove(0));

     let config = ServerConfig::builder()
         .with_safe_defaults()
         .with_no_client_auth()
         .with_single_cert(cert_chain, key)?;
     ```

   - Started HTTPS server:
     ```rust
     HttpServer::new(move || {
         App::new()
             .wrap(Logger::default())
             .route("/health", web::get().to(health_check))
     })
     .bind_rustls("127.0.0.1:8443", config)?
     .run()
     .await
     ```

4. **Verified endpoint with PowerShell:**

   ```powershell
   Invoke-RestMethod -Uri "https://localhost:8443/health" -Method Get
   ```

   ✅ Returned:
   ```json
   {
     "status": "ok"
   }
   ```

---

## 🌍 Future Plan: Let’s Encrypt (for Production)

To switch to Let's Encrypt in production:

- Use [acme-client](https://crates.io/crates/acme-client) or [rcgen](https://crates.io/crates/rcgen)
- Automate challenge-response validation
- Auto-renew every 90 days

---

## 📂 File Structure Summary

```bash
├── cert.pem                # Self-signed certificate (dev only)
├── key.pem                 # Private key
├── src/
│   ├── main.rs             # HTTPS setup with rustls
│   ├── routes/
│   │   └── mod.rs
│   └── handlers.rs
├── Cargo.toml
└── README.md
```

---

## ✅ Completed

- [x] HTTPS integrated using rustls
- [x] Self-signed certificate working
- [x] Server responds securely to `/health`, `/ingest`, `/alerts`
- [x] Ready for production TLS switch (Let's Encrypt)