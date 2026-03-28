from machine import Pin, PWM
import time

buzzer = PWM(Pin(46))

# prueba diferentes configuraciones
frecuencia = 3000
volumen = 1023  # 0 - 1023

buzzer.freq(frecuencia)

print("Probando buzzer...")

buzzer.duty(volumen)
time.sleep(1)
buzzer.duty(0)