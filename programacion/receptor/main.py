from machine import Pin, PWM
import uasyncio as asyncio
import time
import network
import espnow
import ujson

# =========================
# ARRANQUE SEGURO (L9110S)
# =========================
for pin in [4,5,6,7,15,16]:
    Pin(pin, Pin.OUT).value(0)

time.sleep(0.2)

# =========================
# WIFI + ESP-NOW
# =========================
wlan = network.WLAN(network.STA_IF)
wlan.active(True)

esp = espnow.ESPNow()
esp.active(True)

print("ESP-NOW listo")
mac_local = wlan.config('mac')
print("MAC:", mac_local)

# MAC del transmisor (interfaz con OLED)
MAC_TRANSMISOR = b'\x48\x31\xb7\x3e\x5d\x44'  # CAMBIAR POR LA MAC DEL TRANSMISOR

try:
    esp.add_peer(MAC_TRANSMISOR)
    print("Peer agregado correctamente")
except:
    print("Peer ya existente")

# =========================
# VARIABLES DE CONFIGURACIÓN
# =========================
cintas_velocidad = 700
cintas_tiempo = 5.0
compuerta_velocidad = 700
compuerta_cerrar = 1.2
compuerta_abrir = 0.9
giro_velocidad = 700
giro_tiempo = 2.0
tiempo_espera = 1.0
tiempo_entre_etapas = 1.0
meta_produccion = 100
produccion_actual = 0

paso_rampa = 50
delay_rampa = 0.05

# =========================
# BOTONES
# =========================
start_btn = Pin(12, Pin.IN, Pin.PULL_UP)
stop_btn = Pin(11, Pin.IN, Pin.PULL_UP)

def stop_presionado():
    return stop_btn.value() == 1

def start_presionado():
    return start_btn.value() == 0

# =========================
# BUZZER
# =========================
buzzer = PWM(Pin(46))
buzzer.freq(3000)
buzzer.duty(0)

async def beep(duracion=0.1):
    buzzer.duty(900)
    await asyncio.sleep(duracion)
    buzzer.duty(0)

async def beep_stop():
    for _ in range(2):
        buzzer.duty(900)
        await asyncio.sleep(0.15)
        buzzer.duty(0)
        await asyncio.sleep(0.1)

async def beep_start():
    buzzer.duty(900)
    await asyncio.sleep(0.2)
    buzzer.duty(0)
    await asyncio.sleep(0.1)
    buzzer.duty(900)
    await asyncio.sleep(0.2)
    buzzer.duty(0)

async def beep_completado():
    buzzer.duty(900)
    await asyncio.sleep(0.1)
    buzzer.duty(0)
    await asyncio.sleep(0.05)
    buzzer.duty(900)
    await asyncio.sleep(0.1)
    buzzer.duty(0)

async def beep_error():
    for _ in range(3):
        buzzer.duty(900)
        await asyncio.sleep(0.1)
        buzzer.duty(0)
        await asyncio.sleep(0.1)

# =========================
# MOTORES L9110S
# =========================
# M1 - Cintas
m1_a = Pin(4, Pin.OUT)
m1_b = Pin(5, Pin.OUT)
m1_pwm = PWM(m1_a)
m1_pwm.freq(1000)
m1_pwm.duty(0)
m1_b.value(0)

# M2 - Compuerta
m2_a = Pin(6, Pin.OUT)
m2_b = Pin(7, Pin.OUT)
m2_pwm = PWM(m2_a)
m2_pwm.freq(1000)
m2_pwm.duty(0)
m2_b.value(0)

# M3 - Giro
m3_a = Pin(16, Pin.OUT)
m3_b = Pin(15, Pin.OUT)
m3_pwm = PWM(m3_a)
m3_pwm.freq(1000)
m3_pwm.duty(0)
m3_b.value(0)

# =========================
# ESTADO
# =========================
proceso_activo = False
estado = "STOP"
comando_pendiente = None
transmisor_conectado = False
ultimo_recibido = time.time()

# =========================
# FUNCIONES MOTORES
# =========================
def stop_all():
    m1_pwm.duty(0); m1_b.value(0)
    m2_pwm.duty(0); m2_b.value(0)
    m3_pwm.duty(0); m3_b.value(0)

def m1_forward(v):
    m1_b.value(0)
    m1_pwm.duty(v)

def m2_cerrar(v):
    m2_b.value(0)
    m2_pwm.duty(v)

def m2_abrir(v):
    m2_pwm.duty(0)
    m2_b.value(1)

def m3_start(v):
    m3_b.value(0)
    m3_pwm.duty(v)

def m3_stop():
    m3_pwm.duty(0)
    m3_b.value(0)

# =========================
# RAMPA SUAVE
# =========================
async def rampa():
    for v in range(0, cintas_velocidad, paso_rampa):
        if stop_presionado() or not proceso_activo:
            stop_all()
            return False
        m1_forward(v)
        await asyncio.sleep(delay_rampa)
    return True

# =========================
# ESPERA CON VERIFICACIÓN DE STOP
# =========================
async def esperar(segundos):
    inicio = time.ticks_ms()
    duracion = int(segundos * 1000)

    while time.ticks_diff(time.ticks_ms(), inicio) < duracion:
        if stop_presionado() or not proceso_activo:
            stop_all()
            return False
        await asyncio.sleep(0.01)

    return True

# =========================
# ENVIAR ESTADO AL TRANSMISOR
# =========================
async def enviar_estado():
    try:
        datos = {
            "tipo": "estado",
            "estado": estado,
            "produccion_actual": produccion_actual,
            "proceso_activo": proceso_activo,
            "meta_produccion": meta_produccion
        }
        esp.send(MAC_TRANSMISOR, ujson.dumps(datos))
        return True
    except Exception as e:
        return False

# =========================
# PROCESO PRINCIPAL
# =========================
async def proceso():
    global proceso_activo, estado, produccion_actual, comando_pendiente

    while True:
        if comando_pendiente == "start":
            proceso_activo = True
            produccion_actual = 0
            estado = "RUN"
            asyncio.create_task(beep_start())
            print("\n🏁 PROCESO INICIADO")
            await enviar_estado()
            comando_pendiente = None
            
        elif comando_pendiente == "stop":
            proceso_activo = False
            stop_all()
            estado = "STOP"
            asyncio.create_task(beep_stop())
            print("\n🛑 PROCESO DETENIDO")
            await enviar_estado()
            comando_pendiente = None

        if stop_presionado():
            if proceso_activo:
                stop_all()
                proceso_activo = False
                estado = "STOP"
                asyncio.create_task(beep_stop())
                print("\n🛑 PROCESO DETENIDO (botón local)")
                await enviar_estado()
            await asyncio.sleep(0.1)
            continue

        if start_presionado() and not proceso_activo:
            proceso_activo = True
            produccion_actual = 0
            estado = "RUN"
            asyncio.create_task(beep_start())
            print("\n🏁 PROCESO INICIADO (botón local)")
            await enviar_estado()

        if proceso_activo:
            estado = "CINTAS"
            print(f"\n🔵 [{produccion_actual+1}/{meta_produccion}] Cintas ON - {cintas_tiempo}s")
            await enviar_estado()
            
            if not await rampa(): 
                proceso_activo = False
                estado = "STOP"
                await enviar_estado()
                continue
            if not await esperar(cintas_tiempo): 
                proceso_activo = False
                estado = "STOP"
                await enviar_estado()
                continue

            stop_all()
            
            estado = "PAUSA"
            if not await esperar(tiempo_entre_etapas): 
                proceso_activo = False
                estado = "STOP"
                await enviar_estado()
                continue

            estado = "CERRANDO"
            print(f"🔒 Cerrando compuerta - {compuerta_cerrar}s")
            await enviar_estado()
            m2_cerrar(compuerta_velocidad)
            if not await esperar(compuerta_cerrar): 
                proceso_activo = False
                estado = "STOP"
                await enviar_estado()
                continue
            m2_pwm.duty(0)

            if not await esperar(tiempo_entre_etapas): 
                proceso_activo = False
                estado = "STOP"
                await enviar_estado()
                continue

            estado = "GIRO"
            print(f"🔄 Girando - {giro_tiempo}s")
            await enviar_estado()
            m3_start(giro_velocidad)
            if not await esperar(giro_tiempo): 
                proceso_activo = False
                estado = "STOP"
                await enviar_estado()
                continue
            m3_stop()

            if not await esperar(tiempo_entre_etapas): 
                proceso_activo = False
                estado = "STOP"
                await enviar_estado()
                continue

            estado = "ABRIENDO"
            print(f"🔓 Abriendo compuerta - {compuerta_abrir}s")
            await enviar_estado()
            m2_abrir(compuerta_velocidad)
            if not await esperar(compuerta_abrir): 
                proceso_activo = False
                estado = "STOP"
                await enviar_estado()
                continue
            m2_b.value(0)

            if not await esperar(tiempo_entre_etapas): 
                proceso_activo = False
                estado = "STOP"
                await enviar_estado()
                continue

            # ✅ CICLO COMPLETADO
            produccion_actual += 1
            print(f"\n✅ CICLO COMPLETADO! Producción: {produccion_actual}/{meta_produccion}")
            asyncio.create_task(beep_completado())
            await enviar_estado()

            if produccion_actual >= meta_produccion:
                proceso_activo = False
                estado = "STOP"
                asyncio.create_task(beep_stop())
                print(f"\n🏆 META ALCANZADA!")
                await enviar_estado()
                continue

            estado = "ESPERA"
            print(f"⏱️ Espera entre ciclos - {tiempo_espera}s")
            await enviar_estado()
            if not await esperar(tiempo_espera): 
                proceso_activo = False
                estado = "STOP"
                await enviar_estado()
                continue

            estado = "RUN"

        await asyncio.sleep(0.1)

# =========================
# RECIBIR DATOS DEL TRANSMISOR
# =========================
async def recibir_datos():
    global cintas_velocidad, cintas_tiempo, compuerta_velocidad
    global compuerta_cerrar, compuerta_abrir, giro_velocidad, giro_tiempo
    global tiempo_espera, meta_produccion, comando_pendiente, transmisor_conectado, ultimo_recibido

    while True:
        try:
            host, msg = esp.recv(0)

            if msg:
                ultimo_recibido = time.time()
                
                if not transmisor_conectado:
                    transmisor_conectado = True
                    print("\n✅ TRANSMISOR CONECTADO")
                    asyncio.create_task(beep(0.1))
                
                data = ujson.loads(msg)
                print("\n📥 Recibido:", data)

                if data.get("tipo") == "comando":
                    if data.get("comando") == "start":
                        comando_pendiente = "start"
                    elif data.get("comando") == "stop":
                        comando_pendiente = "stop"

                elif data.get("tipo") == "config":
                    if "cintas_velocidad" in data:
                        cintas_velocidad = int(data["cintas_velocidad"])
                        print(f"  cintas_velocidad: {cintas_velocidad}")
                    if "cintas_tiempo" in data:
                        cintas_tiempo = float(data["cintas_tiempo"])
                        print(f"  cintas_tiempo: {cintas_tiempo}s")
                    if "compuerta_velocidad" in data:
                        compuerta_velocidad = int(data["compuerta_velocidad"])
                        print(f"  compuerta_velocidad: {compuerta_velocidad}")
                    if "compuerta_cerrar" in data:
                        compuerta_cerrar = float(data["compuerta_cerrar"])
                        print(f"  compuerta_cerrar: {compuerta_cerrar}s")
                    if "compuerta_abrir" in data:
                        compuerta_abrir = float(data["compuerta_abrir"])
                        print(f"  compuerta_abrir: {compuerta_abrir}s")
                    if "giro_velocidad" in data:
                        giro_velocidad = int(data["giro_velocidad"])
                        print(f"  giro_velocidad: {giro_velocidad}")
                    if "giro_tiempo" in data:
                        giro_tiempo = float(data["giro_tiempo"])
                        print(f"  giro_tiempo: {giro_tiempo}s")
                    if "tiempo_espera" in data:
                        tiempo_espera = float(data["tiempo_espera"])
                        print(f"  tiempo_espera: {tiempo_espera}s")
                    if "meta_produccion" in data:
                        meta_produccion = int(data["meta_produccion"])
                        print(f"  meta_produccion: {meta_produccion}")
                    
                    asyncio.create_task(beep(0.1))
                    
        except Exception as e:
            pass

        await asyncio.sleep(0.05)

# =========================
# ENVÍO PERIÓDICO DE ESTADO
# =========================
async def enviar_estado_periodico():
    while True:
        if transmisor_conectado:
            await enviar_estado()
        await asyncio.sleep(2)

# =========================
# VERIFICAR CONEXIÓN
# =========================
async def verificar_conexion():
    global transmisor_conectado, ultimo_recibido
    
    while True:
        if time.time() - ultimo_recibido > 5:
            if transmisor_conectado:
                transmisor_conectado = False
                print("\n⚠️ TRANSMISOR DESCONECTADO")
                asyncio.create_task(beep_error())
        await asyncio.sleep(2)

# =========================
# MAIN
# =========================
async def main():
    stop_all()
    
    asyncio.create_task(proceso())
    asyncio.create_task(recibir_datos())
    asyncio.create_task(enviar_estado_periodico())
    asyncio.create_task(verificar_conexion())

    print("=" * 50)
    print("🏭 SISTEMA RECEPTOR")
    print(f"📡 MAC: {mac_local}")
    print("✅ Operando en modo autónomo")
    print("=" * 50)

    while True:
        await asyncio.sleep(1)

print("Iniciando...")
time.sleep(2)

asyncio.run(main())