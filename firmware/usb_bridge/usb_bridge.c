/*
 * MacroDeck USB bridge for the Uno R3 ATmega16U2.
 *
 * Composite device: CDC-ACM serial (so the desktop app keeps working) plus a
 * 24-button HID gamepad. The 328P talks to this chip over USART1; every
 * BTN|n|DOWN and BTN|n|UP line is mirrored into the HID report, and all serial
 * traffic is forwarded to the host unchanged.
 */

#include "Descriptors.h"

#include <LUFA/Drivers/USB/USB.h>
#include <LUFA/Platform/Platform.h>

#include <avr/io.h>
#include <avr/interrupt.h>
#include <avr/power.h>
#include <avr/wdt.h>
#include <stdlib.h>
#include <string.h>

#define BUTTON_COUNT   24
#define REPORT_LENGTH  4
#define LINE_BUFFER    72

USB_ClassInfo_CDC_Device_t VirtualSerial_CDC_Interface =
	{
		.Config =
			{
				.ControlInterfaceNumber   = INTERFACE_ID_CDC_CCI,
				.DataINEndpoint           =
					{
						.Address          = CDC_DATA_IN_EPADDR,
						.Size             = CDC_DATA_EPSIZE,
						.Banks            = 1,
					},
				.DataOUTEndpoint          =
					{
						.Address          = CDC_DATA_OUT_EPADDR,
						.Size             = CDC_DATA_EPSIZE,
						.Banks            = 1,
					},
				.NotificationEndpoint     =
					{
						.Address          = CDC_NOTIFICATION_EPADDR,
						.Size             = CDC_NOTIFICATION_EPSIZE,
						.Banks            = 1,
					},
			},
	};

static uint8_t PrevGamepadReport[REPORT_LENGTH];

USB_ClassInfo_HID_Device_t Gamepad_HID_Interface =
	{
		.Config =
			{
				.InterfaceNumber        = INTERFACE_ID_HID,
				.ReportINEndpoint       =
					{
						.Address        = HID_EPADDR,
						.Size           = HID_EPSIZE,
						.Banks          = 1,
					},
				.PrevReportINBuffer     = PrevGamepadReport,
				.PrevReportINBufferSize = sizeof(PrevGamepadReport),
			},
	};

// 24 buttons packed into 3 bytes, bit 0 of byte 0 is button 1.
static uint8_t ButtonBits[3];

static char    LineBuffer[LINE_BUFFER];
static uint8_t LineLength;

static void uart_init(void)
{
	// 16 MHz, 115200 baud, double speed: 16e6 / (8 * (16 + 1)) = 117647.
	UBRR1  = 16;
	UCSR1A = (1 << U2X1);
	UCSR1B = (1 << RXEN1) | (1 << TXEN1);
	UCSR1C = (1 << UCSZ11) | (1 << UCSZ10);
}

static void uart_write(uint8_t byte)
{
	while (!(UCSR1A & (1 << UDRE1)))
	{
	}

	UDR1 = byte;
}

static void handle_line(char *line)
{
	if (strncmp(line, "BTN|", 4) != 0)
	{
		return;
	}

	char *cursor = line + 4;
	int id = atoi(cursor);
	char *bar = strchr(cursor, '|');

	if (bar == NULL || id < 1 || id > BUTTON_COUNT)
	{
		return;
	}

	uint8_t index = (uint8_t)(id - 1);
	uint8_t mask  = (uint8_t)(1 << (index % 8));
	uint8_t *byte = &ButtonBits[index / 8];
	const char *state = bar + 1;

	if (strcmp(state, "DOWN") == 0)
	{
		*byte |= mask;
	}
	else if (strcmp(state, "UP") == 0)
	{
		*byte &= (uint8_t)~mask;
	}
}

static void SetupHardware(void)
{
	MCUSR &= ~(1 << WDRF);
	wdt_disable();

	clock_prescale_set(clock_div_1);

	uart_init();

	USB_Init();
}

bool CALLBACK_HID_Device_CreateHIDReport(USB_ClassInfo_HID_Device_t* const HIDInterfaceInfo,
                                         uint8_t* const ReportID,
                                         const uint8_t ReportType,
                                         void* ReportData,
                                         uint16_t* const ReportSize)
{
	uint8_t *data = (uint8_t*)ReportData;

	data[0] = ButtonBits[0];
	data[1] = ButtonBits[1];
	data[2] = ButtonBits[2];
	data[3] = 0;

	*ReportSize = REPORT_LENGTH;

	return true;
}

void CALLBACK_HID_Device_ProcessHIDReport(USB_ClassInfo_HID_Device_t* const HIDInterfaceInfo,
                                          const uint8_t ReportID,
                                          const uint8_t ReportType,
                                          const void* ReportData,
                                          const uint16_t ReportSize)
{
	// The gamepad has no output reports.
}

int main(void)
{
	SetupHardware();
	GlobalInterruptEnable();

	for (;;)
	{
		// 328P -> host, and BTN lines into the HID report.
		while (UCSR1A & (1 << RXC1))
		{
			char c = (char)UDR1;

			if (c == '\n')
			{
				LineBuffer[LineLength] = '\0';

				if (LineLength > 0)
				{
					handle_line(LineBuffer);
				}

				LineLength = 0;
			}
			else if (c != '\r')
			{
				if (LineLength < LINE_BUFFER - 1)
				{
					LineBuffer[LineLength++] = c;
				}
				else
				{
					LineLength = 0;
				}
			}
		}

		// Host -> 328P.
		int16_t received = CDC_Device_ReceiveByte(&VirtualSerial_CDC_Interface);

		if (received >= 0)
		{
			uart_write((uint8_t)received);
		}

		CDC_Device_USBTask(&VirtualSerial_CDC_Interface);
		HID_Device_USBTask(&Gamepad_HID_Interface);
		USB_USBTask();
	}
}
