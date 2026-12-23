MCU          = atmega16u2
ARCH         = AVR8
BOARD        = BOARD_NONE
F_CPU        = 16000000
F_USB        = 16000000
OPTIMIZATION = s
TARGET       = usb_bridge
SRC          = $(TARGET).c Descriptors.c
CC_FLAGS     = -DUSE_LUFA_CONFIG_HEADER -IConfig
LD_FLAGS     =

LUFA_PATH   ?= /Users/jwmoorey/MacroDeck/lufa/LUFA
DMBS_PATH   ?= $(LUFA_PATH)/Build/DMBS/DMBS

all:

include $(LUFA_PATH)/Build/LUFA/lufa-gcc.mk
include $(LUFA_PATH)/Build/LUFA/lufa-sources.mk

SRC += $(LUFA_SRC_USB) $(LUFA_SRC_USBCLASS)

include $(DMBS_PATH)/core.mk
include $(DMBS_PATH)/gcc.mk
include $(DMBS_PATH)/dfu.mk
