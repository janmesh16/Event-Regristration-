from config import get_config
from app import create_app

cfg = get_config()
app = create_app()

if __name__ == '__main__':
    app.run(host=cfg.HOST, port=cfg.PORT, debug=cfg.DEBUG)
