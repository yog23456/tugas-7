REDIS_HOST = "localhost"
REDIS_PORT = 6379
REDIS_DB = 0

# Simulasi tiket
TOTAL_TIKET = 100 
JUMLAH_REQUEST = 500    

# Redis lock settings
LOCK_NAME = "tiket_lock"
LOCK_TIMEOUT = 10       # Timeout lock dalam detik (mencegah deadlock)

# Key Redis untuk menyimpan state
KEY_SISA_TIKET = "sisa_tiket"
KEY_LOG_PEMBELI = "log_pembeli"
