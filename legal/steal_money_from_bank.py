
import time
import random
import sys
import os

RED = "\033[91m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
CYAN = "\033[96m"
WHITE = "\033[97m"
RESET = "\033[0m"

def slow_print(message, delay=0.04, color=WHITE):
    sys.stdout.write(color)
    for char in message:
        sys.stdout.write(char)
        sys.stdout.flush()
        time.sleep(delay)
    print(RESET)


def loading(message, duration=3):
    sys.stdout.write(YELLOW + message)
    sys.stdout.flush()

    for _ in range(25):
        sys.stdout.write("#")
        sys.stdout.flush()
        time.sleep(duration / 25)

    print(RESET)


def main():

    os.system("cls" if os.name == "nt" else "clear")

    print(RED + "=" * 65)
    slow_print("          CLASSIFIED CYBER OPERATIONS TERMINAL", 0.04, RED)
    print("=" * 65 + RESET)

    time.sleep(2)

    slow_print("[SYSTEM] Initializing simulation environment...", 0.06)
    time.sleep(2)

    slow_print("[WARNING] Unauthorized access scenario detected.", 0.05, RED)
    time.sleep(2)

    slow_print("[TARGET] BANK OF GHANA - SIMULATED ENVIRONMENT", 0.05, CYAN)
    time.sleep(2)

    loading("[SYSTEM] Establishing simulated connection: ", 3)

    slow_print("[STATUS] Connection simulation initialized.", 0.05, GREEN)
    time.sleep(2)

    messages = [
        "[PROCESS] Analyzing fictional security architecture...",
        "[PROCESS] Simulating encrypted authentication...",
        "[SYSTEM] Security verification in progress...",
        "[ALERT] Unauthorized access attempt detected.",
        "[WARNING] Security monitoring activated.",
        "[PROCESS] Simulating firewall response...",
        "[ALERT] Multiple security restrictions encountered.",
        "[SYSTEM] Access authorization: DENIED.",
        "[WARNING] Security lockdown simulation initiated.",
        "[PROCESS] Terminating simulated session...",
    ]

    for message in messages:
        slow_print(message, random.uniform(0.035, 0.075))
        time.sleep(random.uniform(1.2, 2.3))

    print()

    loading("[SYSTEM] Final security verification: ", 4)

    print()

    slow_print(
        "CRITICAL SECURITY ALERT",
        0.12,
        RED
    )

    time.sleep(2)

    slow_print(
        "ACCESS TO BANK OF GHANA: PERMANENTLY DENIED",
        0.08,
        RED
    )

    time.sleep(2)

    print()

    slow_print(
        "You can no longer steal money from Bank of Ghana.",
        0.08,
        RED
    )

    print()

    input("Press ENTER to view the final system report...")

    print()

    slow_print(
        "[FINAL REPORT] All simulated access attempts have failed.",
        0.05,
        YELLOW
    )

    time.sleep(2)

    slow_print(
        "[SYSTEM] Reason: Your computer has been identified "
        "as a government calculator.",
        0.06,
        GREEN
    )

    time.sleep(2)

    slow_print(
        "[SYSTEM] SIMULATION TERMINATED.",
        0.08,
        RED
    )

    print()


if __name__ == "__main__":
    try:
        main()

    except KeyboardInterrupt:
        print(RED + "\nSIMULATION INTERRUPTED." + RESET)
