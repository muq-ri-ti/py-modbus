import time
from pymodbus.exceptions import ConnectionException, ModbusIOException

try:
    # Pymodbus 3.x
    from pymodbus.client import ModbusSerialClient
except ImportError:
    # Pymodbus 2.x
    from pymodbus.client.sync import ModbusSerialClient

# 1. Serial communication settings (retained)
client = ModbusSerialClient(
    port="COM9",
    baudrate=9600,
    bytesize=8,
    parity="E",
    stopbits=1,
    timeout=1.0
)

# 2. Target slaves, registers, and coil parameters
SLAVE_IDS = list(range(1, 24))   # Slave IDs 1 through 23
START_ADDRESS = 0                # Starting holding register address
REGISTER_COUNT = 7               # Number of holding registers to read

COIL_START_ADDRESS = 32          # 0-based start address (1-based: 33)
COIL_COUNT = 8                   # 8 output channels: addresses 32 to 39

# Choose which pattern to run: "pattern1", "pattern2", or "both"
PATTERN_MODE = "both"

# Timing controls (in seconds)
TURNAROUND_DELAY = 0.1           # Delay after every Modbus read/write (prevents bus clash)
STEP_DELAY = 0.2                 # Extra pause between sequential ON/OFF steps
CYCLE_DELAY = 1.0                # Pause between full continuous loops


def write_channel(slave_id, coil_addr, value):
    """Send a single coil write with safe error handling and bus delay."""
    ch_num = (coil_addr - COIL_START_ADDRESS) + 1
    state = "ON" if value else "OFF"
    try:
        res = client.write_coil(
            address=coil_addr,
            value=value,
            device_id=slave_id
        )
    except ModbusIOException as exc:
        print(f"[Slave {slave_id:02d}] CH{ch_num} (Addr {coil_addr}) -> {state} ERROR: {exc}")
    else:
        if res.isError():
            print(f"[Slave {slave_id:02d}] CH{ch_num} (Addr {coil_addr}) -> {state} TIMEOUT/ERROR")
        else:
            print(f"[Slave {slave_id:02d}] CH{ch_num} (Addr {coil_addr}) -> {state} OK")
    finally:
        time.sleep(TURNAROUND_DELAY)


def read_registers(slave_id):
    """Read holding registers with safe error handling and bus delay."""
    try:
        res = client.read_holding_registers(
            address=START_ADDRESS,
            count=REGISTER_COUNT,
            device_id=slave_id
        )
    except ModbusIOException as exc:
        print(f"[Slave {slave_id:02d}] READ ERROR: {exc}")
    else:
        if res.isError():
            print(f"[Slave {slave_id:02d}] READ TIMEOUT/ERROR")
        else:
            print(f"[Slave {slave_id:02d}] Registers: {res.registers}")
    finally:
        time.sleep(TURNAROUND_DELAY)


def run_pattern_1():
    """Pattern 1: One channel at a time ON/OFF across all slaves (CH1 -> CH8)."""
    print("\n>>> STARTING PATTERN 1: Channel-by-Channel Across All Slaves <<<")
    for offset in range(COIL_COUNT):
        coil_addr = COIL_START_ADDRESS + offset
        ch_num = offset + 1

        # 1. Turn ONLY this channel ON across all slaves
        print(f"\n--- Pattern 1: CH{ch_num} (Addr {coil_addr}) ON ---")
        for slave_id in SLAVE_IDS:
            write_channel(slave_id, coil_addr, True)

        time.sleep(STEP_DELAY)

        # 2. Turn ONLY this channel OFF across all slaves
        print(f"--- Pattern 1: CH{ch_num} (Addr {coil_addr}) OFF ---")
        for slave_id in SLAVE_IDS:
            write_channel(slave_id, coil_addr, False)

        time.sleep(STEP_DELAY)


def run_pattern_2():
    """
    Pattern 2: Rolling slave wave.
    Slave 1 turns CH1..CH8 ON sequentially.
    Then for each next slave, current slave turns CH1..CH8 ON while
    the previous slave turns CH1..CH8 OFF sequentially step-by-step.
    Finally, the last slave turns CH1..CH8 OFF sequentially.
    """
    print("\n>>> STARTING PATTERN 2: Rolling Slave Wave (CH1..CH8) <<<")
    if not SLAVE_IDS:
        return

    # 1. Turn ON CH1..CH8 sequentially on the first slave (Slave 1)
    first_slave = SLAVE_IDS[0]
    print(f"\n--- Pattern 2: Slave {first_slave:02d} CH1..CH8 ON ---")
    for offset in range(COIL_COUNT):
        write_channel(first_slave, COIL_START_ADDRESS + offset, True)
        time.sleep(STEP_DELAY)

    # 2. Hand over slave-by-slave: current slave ON, previous slave OFF
    for i in range(1, len(SLAVE_IDS)):
        curr_slave = SLAVE_IDS[i]
        prev_slave = SLAVE_IDS[i - 1]
        print(f"\n--- Pattern 2: Slave {curr_slave:02d} ON / Slave {prev_slave:02d} OFF (CH1..CH8) ---")
        for offset in range(COIL_COUNT):
            coil_addr = COIL_START_ADDRESS + offset
            write_channel(curr_slave, coil_addr, True)
            write_channel(prev_slave, coil_addr, False)
            time.sleep(STEP_DELAY)

    # 3. Turn OFF CH1..CH8 sequentially on the last slave (Slave 23)
    last_slave = SLAVE_IDS[-1]
    print(f"\n--- Pattern 2: Slave {last_slave:02d} CH1..CH8 OFF (finish) ---")
    for offset in range(COIL_COUNT):
        write_channel(last_slave, COIL_START_ADDRESS + offset, False)
        time.sleep(STEP_DELAY)


def run_continuous_loop():
    try:
        if not client.connect():
            print("Failed to open COM10.")
            return

        cycle = 1
        while True:
            print(f"\n========== CYCLE {cycle} START ==========")

            if PATTERN_MODE in ("pattern1", "both"):
                run_pattern_1()

            if PATTERN_MODE in ("pattern2", "both"):
                run_pattern_2()

            # Read holding registers from all slaves after the pattern finishes
            print("\n--- Reading holding registers ---")
            for slave_id in SLAVE_IDS:
                read_registers(slave_id)

            print(f"========== CYCLE {cycle} COMPLETE ==========")
            cycle += 1
            time.sleep(CYCLE_DELAY)

    except ConnectionException as exc:
        print(f"Serial connection failed: {exc}")
    except KeyboardInterrupt:
        print("\nStopped by user.")
    finally:
        client.close()


if __name__ == "__main__":
    run_continuous_loop()