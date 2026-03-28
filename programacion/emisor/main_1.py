from machine import Pin, ADC, I2C, PWM
import ssd1306
import time

# =========================
# OLED
# =========================
i2c = I2C(0, scl=Pin(5), sda=Pin(18))
oled = ssd1306.SSD1306_I2C(128, 64, i2c)

# =========================
# JOYSTICK
# =========================
joy_y = ADC(Pin(2))
joy_y.atten(ADC.ATTN_11DB)

# =========================
# BUZZER
# =========================
buzzer = PWM(Pin(7))
buzzer.freq(3000)
buzzer.duty(0)

def beep():
    buzzer.duty(800)
    time.sleep(0.05)
    buzzer.duty(0)

def beep_largo():
    buzzer.duty(800)
    time.sleep(0.2)
    buzzer.duty(0)

# =========================
# FILTRO
# =========================
def leer_promedio(n=8):
    return sum(joy_y.read() for _ in range(n)) // n

# =========================
# CALIBRACIÓN
# =========================
oled.fill(0)
oled.text("Calibrando...", 0, 20)
oled.show()

time.sleep(2)

centro = sum(joy_y.read() for _ in range(50)) // 50
margen = 400

CENTRO_MIN = centro - margen
CENTRO_MAX = centro + margen

beep()
time.sleep(0.2)
beep()

# =========================
# PARÁMETROS
# =========================
parametros = {
    "Cintas": {
        "Velocidad": {"val": 700, "min": 0, "max": 1023, "step": 10},
        "Tiempo": {"val": 5.0, "min": 0.1, "max": 20, "step": 0.1}
    },
    "Compuerta": {
        "Velocidad": {"val": 700, "min": 0, "max": 1023, "step": 10},
        "Cerrar": {"val": 1.2, "min": 0.1, "max": 10, "step": 0.1},
        "Abrir": {"val": 0.9, "min": 0.1, "max": 10, "step": 0.1}
    },
    "Giro": {
        "Velocidad": {"val": 700, "min": 0, "max": 1023, "step": 10},
        "Tiempo": {"val": 2.0, "min": 0.1, "max": 10, "step": 0.1}
    }
}

menu = ["INICIAR", "DETENER", "Cintas", "Compuerta", "Giro"]

# =========================
# ESTADOS
# =========================
estado_ui = "MAIN"
estado_sistema = "STOP"

idx = 0
idx_sub = 0
estado_joy = "CENTRO"

btn = Pin(3, Pin.IN, Pin.PULL_DOWN)
last_btn = 0

# =========================
# FORMATO
# =========================
def format_val(val):
    if isinstance(val, float):
        return "{:.2f} s".format(val)
    else:
        return str(int(val))

# =========================
# UI
# =========================
def draw():
    oled.fill(0)

    oled.text("ESTADO:", 0, 0)
    oled.text(estado_sistema, 70, 0)

    if estado_ui == "MAIN":
        for i, item in enumerate(menu):
            y = 12 + i*10
            if i == idx:
                oled.text(">", 0, y)
            oled.text(item, 10, y)

    elif estado_ui == "SUB":
        cat = menu[idx]
        keys = list(parametros[cat].keys()) + ["VOLVER"]

        oled.text(cat,  0, 12)

        for i, k in enumerate(keys):
            y = 24 + i*10
            if i == idx_sub:
                oled.text(">", 0, y)
            oled.text(k, 10, y)

    elif estado_ui == "EDIT":
        cat = menu[idx]
        key = list(parametros[cat].keys())[idx_sub]
        val = parametros[cat][key]["val"]

        oled.text("EDITAR", 0, 0)
        oled.text(key, 0, 20)
        oled.text(format_val(val), 0, 40)

    oled.show()

# =========================
# LOOP
# =========================
while True:

    y = leer_promedio()

    # JOYSTICK
    if y < CENTRO_MIN:
        nuevo = "ARRIBA"
    elif y > CENTRO_MAX:
        nuevo = "ABAJO"
    else:
        nuevo = "CENTRO"

    if nuevo != estado_joy:

        if estado_ui == "EDIT":
            cat = menu[idx]
            key = list(parametros[cat].keys())[idx_sub]
            p = parametros[cat][key]

            if nuevo == "ARRIBA":
                p["val"] += p["step"]
            elif nuevo == "ABAJO":
                p["val"] -= p["step"]

            p["val"] = max(p["min"], min(p["max"], p["val"]))

        else:
            if nuevo == "ARRIBA":
                if estado_ui == "MAIN":
                    idx = max(0, idx - 1)
                else:
                    idx_sub = max(0, idx_sub - 1)

            elif nuevo == "ABAJO":
                if estado_ui == "MAIN":
                    idx = min(len(menu)-1, idx + 1)
                else:
                    cat = menu[idx]
                    total = len(parametros[cat]) + 1
                    idx_sub = min(total-1, idx_sub + 1)

        beep()
        estado_joy = nuevo

    # BOTÓN
    if btn.value() == 1 and last_btn == 0:

        beep()

        if estado_ui == "MAIN":
            sel = menu[idx]

            if sel == "INICIAR":
                estado_sistema = "RUN"
                beep_largo()

            elif sel == "DETENER":
                estado_sistema = "STOP"
                beep_largo()

            else:
                estado_ui = "SUB"
                idx_sub = 0

        elif estado_ui == "SUB":
            cat = menu[idx]
            keys = list(parametros[cat].keys()) + ["VOLVER"]

            if keys[idx_sub] == "VOLVER":
                estado_ui = "MAIN"
            else:
                estado_ui = "EDIT"

        elif estado_ui == "EDIT":
            estado_ui = "SUB"

        time.sleep(0.2)

    last_btn = btn.value()

    draw()
    time.sleep(0.05)