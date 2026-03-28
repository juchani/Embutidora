from machine import Pin, PWM
import uasyncio as asyncio
import time

# =========================
# CONFIGURACIÓN
# =========================
start_btn = Pin(12, Pin.IN, Pin.PULL_UP)
stop_btn  = Pin(11, Pin.IN, Pin.PULL_UP)

# BUZZER
buzzer = PWM(Pin(46))
buzzer.freq(2000)
buzzer.duty(0)  # asegurar apagado

# =========================
# FUNCIONES BUZZER
# =========================
async def beep(duracion=0.1):
    buzzer.duty(512)
    await asyncio.sleep(duracion)
    buzzer.duty(0)

async def beep_start():
    print("START presionado")
    await beep(0.1)
    await asyncio.sleep(0.05)
    await beep(0.1)

async def beep_stop():
    print("STOP presionado (NC)")
    await beep(0.3)

# =========================
# LECTURA DE BOTONES
# =========================
async def leer_botones():
    prev_start = 1
    prev_stop  = 0  # STOP NC inicia en 0

    while True:
        s = start_btn.value()
        p = stop_btn.value()

        # START (NO)
        if s == 0 and prev_start == 1:
            await beep_start()

        # STOP (NC: detectar flanco 0 -> 1)
        if p == 1 and prev_stop == 0:
            await beep_stop()

        prev_start = s
        prev_stop  = p

        await asyncio.sleep(0.05)

# =========================
# MAIN
# =========================
async def main():
    print("Sistema listo")
    asyncio.create_task(leer_botones())

    while True:
        await asyncio.sleep(1)

# =========================
# ARRANQUE
# =========================
print("Inicializando...")
buzzer.duty(0)
time.sleep(0.1)
buzzer.duty(0)

print("Iniciando en 2 segundos...")
time.sleep(2)

asyncio.run(main())