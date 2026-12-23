#ifndef _DESCRIPTORS_H_
#define _DESCRIPTORS_H_

	#include <avr/pgmspace.h>
	#include <LUFA/Drivers/USB/USB.h>

	#define CDC_NOTIFICATION_EPADDR  (ENDPOINT_DIR_IN  | 1)
	#define CDC_DATA_OUT_EPADDR      (ENDPOINT_DIR_OUT | 2)
	#define CDC_DATA_IN_EPADDR       (ENDPOINT_DIR_IN  | 3)
	#define HID_EPADDR               (ENDPOINT_DIR_IN  | 4)

	#define CDC_NOTIFICATION_EPSIZE  8
	#define CDC_DATA_EPSIZE          64
	#define HID_EPSIZE               8

	typedef struct
	{
		USB_Descriptor_Configuration_Header_t Config;

		USB_Descriptor_Interface_Association_t CDC_IAD;
		USB_Descriptor_Interface_t             CDC_ControlInterface;
		USB_CDC_Descriptor_FunctionalHeader_t  CDC_FunctionalHeader;
		USB_CDC_Descriptor_FunctionalACM_t     CDC_FunctionalACM;
		USB_CDC_Descriptor_FunctionalUnion_t   CDC_FunctionalUnion;
		USB_Descriptor_Endpoint_t              CDC_NotificationEndpoint;

		USB_Descriptor_Interface_t             CDC_DataInterface;
		USB_Descriptor_Endpoint_t              CDC_DataOutEndpoint;
		USB_Descriptor_Endpoint_t              CDC_DataInEndpoint;

		USB_Descriptor_Interface_t             HID_Interface;
		USB_HID_Descriptor_HID_t               HID_Descriptor;
		USB_Descriptor_Endpoint_t              HID_ReportINEndpoint;
	} USB_Descriptor_Configuration_t;

	enum InterfaceDescriptors_t
	{
		INTERFACE_ID_CDC_CCI = 0,
		INTERFACE_ID_CDC_DCI = 1,
		INTERFACE_ID_HID     = 2,
	};

	enum StringDescriptors_t
	{
		STRING_ID_Language     = 0,
		STRING_ID_Manufacturer = 1,
		STRING_ID_Product      = 2,
	};

	uint16_t CALLBACK_USB_GetDescriptor(const uint16_t wValue,
	                                    const uint16_t wIndex,
	                                    const void** const DescriptorAddress)
	                                    ATTR_WARN_UNUSED_RESULT ATTR_NON_NULL_PTR_ARG(3);

#endif
