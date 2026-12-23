#ifndef MACRODECK_USB_NAME_H
#define MACRODECK_USB_NAME_H

// Force-included before pins_arduino.h so the guarded USB_NAME picks this up.
// The core's pins_arduino.h defines USB_NAME only when it is not already set.
#define USB_NAME "MacroDeck R4"

#endif
