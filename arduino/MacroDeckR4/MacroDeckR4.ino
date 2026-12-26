/*
 * MacroDeck for the Arduino UNO R4 WiFi.
 *
 * One board does both jobs: it drives the XC4630 touchscreen and presents a
 * 24-button HID gamepad over native USB. No entitlement, no second board.
 *
 * USB is composite: CDC serial (the desktop app) plus HID gamepad (games).
 * Requires the slviajero MCUFRIEND_kbv fork for RA4M1 display support.
 */

#include <HID.h>
#include <MCUFRIEND_kbv.h>
#include <Adafruit_GFX.h>
#include <Fonts/FreeSansBold9pt7b.h>
#include <Fonts/FreeSans9pt7b.h>
#include <TouchScreen.h>
#include <EEPROM.h>
#include <string.h>
#include <stdlib.h>

// Arduino inserts generated function prototypes directly after the includes,
// so this has to be declared before any function that takes it by reference.
struct ButtonConfig;

MCUFRIEND_kbv tft;

// XC4630 touchscreen pins
#define YP A3
#define XM A2
#define YM 9
#define XP 8

TouchScreen ts = TouchScreen(XP, YP, XM, YM, 300);

// Screen
#define SCREEN_W 320
#define SCREEN_H 240

// Touch calibration fallback, used until CALGRID stores real values.
#define TS_LEFT   87
#define TS_RIGHT  903
#define TS_TOP    128
#define TS_BOTTOM 922

// Live calibration, adjustable over serial with CAL|left|right|top|bottom.
// hAxis says which raw axis runs horizontally: 0 = raw x, 1 = raw y.
#define CAL_MAGIC 0x4D

struct Calibration {
  uint8_t magic;
  uint8_t hAxis;
  int16_t hLeft;
  int16_t hRight;
  int16_t vTop;
  int16_t vBottom;
};

Calibration cal;

// Raw touch reporting, toggled with TOUCH|1 and TOUCH|0.
bool touchDebug = false;
unsigned long lastTouchReport = 0;

#define MIN_PRESSURE 10
#define MAX_PRESSURE 1000

// Presses landing in the gaps between buttons snap to the nearest button.
#define TOUCH_SLOP 4

// A press must read as released for this long before the button is released.
// Resistive panels drop out mid-press, which otherwise produces a burst of
// DOWN/UP pairs from a single touch. A read count is not enough because the
// dropout length varies, so this is measured in milliseconds.
#define RELEASE_HOLD_MS 150

#define HEADER_H 28
#define FOOTER_H 28
#define FOOTER_Y 211

#define BUTTON_W 150
#define BUTTON_H 55
#define BUTTON_GAP_X 6
#define BUTTON_GAP_Y 3

#define GRID_X 5
#define GRID_Y 33

#define BUTTONS_PER_PAGE 6

// Pages are no longer a compile-time count. The panel stores up to MAX_PAGES
// pages in its data flash and the desktop app may hold more than that.
#define MAX_PAGES 48
#define MAX_BUTTONS (MAX_PAGES * BUTTONS_PER_PAGE)

// The HID report descriptor fixes the gamepad at 24 buttons, so only the first
// four pages can emit controller input. Later pages are app-side only.
#define HID_BUTTON_COUNT 24

// Per-button fader levels, kept in EEPROM so they survive a reboot.
// Stored separately from the calibration block, with its own magic byte.
#define VOL_MAGIC 0x56
#define VOL_EEPROM_ADDR 32

struct VolumeBlock {
  uint8_t magic;
  uint8_t level[MAX_BUTTONS];
};

VolumeBlock volumes;

void loadVolumes() {
  EEPROM.get(VOL_EEPROM_ADDR, volumes);

  if (volumes.magic != VOL_MAGIC) {
    volumes.magic = VOL_MAGIC;

    for (uint16_t i = 0; i < MAX_BUTTONS; i++) {
      volumes.level[i] = 50;
    }
  }

  for (uint16_t i = 0; i < MAX_BUTTONS; i++) {
    if (volumes.level[i] > 100) {
      volumes.level[i] = 50;
    }
  }
}

// Called when the fader closes rather than on every step, so dragging does
// not wear the data flash.
void saveVolumes() {
  EEPROM.put(VOL_EEPROM_ADDR, volumes);
}

#define FIRMWARE_VERSION "2.1.0-r4"

// Longest accepted command line. Anything longer is discarded whole.
#define SERIAL_BUFFER_SIZE 80

// 24 buttons, 1 bit each, plus 8 bits of padding: a 4-byte input report.
// Identical to REPORT_DESCRIPTOR in desktop/app/controller/macos.py.
static const uint8_t GamepadReport[] = {
  0x05, 0x01,        // Usage Page (Generic Desktop)
  0x09, 0x05,        // Usage (Game Pad)
  0xA1, 0x01,        // Collection (Application)
  0x05, 0x09,        //   Usage Page (Button)
  0x19, 0x01,        //   Usage Minimum (Button 1)
  0x29, 0x18,        //   Usage Maximum (Button 24)
  0x15, 0x00,        //   Logical Minimum (0)
  0x25, 0x01,        //   Logical Maximum (1)
  0x75, 0x01,        //   Report Size (1)
  0x95, 0x18,        //   Report Count (24)
  0x81, 0x02,        //   Input (Data, Variable, Absolute)
  0x95, 0x08,        //   Report Count (8)
  0x81, 0x03,        //   Input (Constant) padding
  0xC0,              // End Collection
};

static HIDSubDescriptor gamepadDescriptor(
    GamepadReport, sizeof(GamepadReport));

// USB starts before setup() on the R4, so the descriptor has to be appended
// from a global constructor. HID_::begin() is declared in this core but never
// implemented, so it must not be called.
struct GamepadDescriptorInstaller {
  GamepadDescriptorInstaller() {
    HID().AppendDescriptor(&gamepadDescriptor);
  }
};

static GamepadDescriptorInstaller gamepadInstaller;

// Button bits as sent to the host, bit 0 of byte 0 is button 1.
static uint8_t hidBits[3];

struct ButtonConfig {
  char label[13];
  uint16_t colour;
  uint8_t icon;
  uint16_t textColour;
  bool customText;
  uint8_t action;
};

// Only the current page lives in RAM. Every page is stored in data flash as
// one record per button, so the panel holds far more pages than it has RAM for
// and a single SET rewrites one record instead of the whole block.
ButtonConfig buttons[BUTTONS_PER_PAGE];

// Last painted state per button, so a redraw only happens when it changes.
bool drawnActive[BUTTONS_PER_PAGE];
bool drawnValid[BUTTONS_PER_PAGE];

// Bumped whenever ButtonConfig changes layout. Records written by an older
// layout are a different size, so they must be discarded rather than read at
// the new stride, which would surface as garbage labels.
#define CFG_MAGIC 0x44
#define CFG_EEPROM_ADDR 384
#define CFG_RECORD_ADDR 400

uint8_t pageCount = 4;

uint16_t buttonRecordAddr(uint16_t index) {
  return (uint16_t)(CFG_RECORD_ADDR + index * sizeof(ButtonConfig));
}

void loadButtonRecord(uint16_t index, ButtonConfig &out) {
  if (index >= MAX_BUTTONS) return;

  EEPROM.get(buttonRecordAddr(index), out);

  if (out.action > 1) out.action = 0;
  out.label[sizeof(out.label) - 1] = '\0';
}

void saveButtonRecord(uint16_t index, const ButtonConfig &in) {
  if (index >= MAX_BUTTONS) return;

  EEPROM.put(buttonRecordAddr(index), in);
}

void resetAllRecords() {
  ButtonConfig def;

  for (uint16_t i = 0; i < MAX_BUTTONS; i++) {
    memset(&def, 0, sizeof(def));
    snprintf(def.label, sizeof(def.label), "Button %u",
             (unsigned)(i % BUTTONS_PER_PAGE) + 1);
    def.colour = 0x3186;
    def.icon = 0;
    def.textColour = 0xFFFF;
    def.customText = false;
    def.action = 0;
    saveButtonRecord(i, def);
  }
}

void loadPageCount() {
  uint8_t magic = 0;
  uint8_t stored = 0;

  EEPROM.get(CFG_EEPROM_ADDR, magic);
  EEPROM.get(CFG_EEPROM_ADDR + 1, stored);

  if (magic != CFG_MAGIC || stored < 1 || stored > MAX_PAGES) {
    pageCount = 4;
    resetAllRecords();
    EEPROM.put(CFG_EEPROM_ADDR, (uint8_t)CFG_MAGIC);
    EEPROM.put(CFG_EEPROM_ADDR + 1, pageCount);
    return;
  }

  pageCount = stored;
}

void savePageCount() {
  EEPROM.put(CFG_EEPROM_ADDR, (uint8_t)CFG_MAGIC);
  EEPROM.put(CFG_EEPROM_ADDR + 1, pageCount);
}

void loadPageIntoCache(uint8_t page) {
  uint16_t first = (uint16_t)page * BUTTONS_PER_PAGE;

  for (uint8_t i = 0; i < BUTTONS_PER_PAGE; i++) {
    loadButtonRecord(first + i, buttons[i]);
    drawnActive[i] = false;
    drawnValid[i] = false;
  }
}

uint8_t currentPage = 0;
int8_t activeButton = -1;
bool displayOk = true;
uint16_t lcdId = 0;

char serialBuffer[SERIAL_BUFFER_SIZE];
uint8_t serialIndex = 0;
bool serialOverflow = false;

uint16_t rgb565(uint8_t r, uint8_t g, uint8_t b) {
  return ((r & 0xF8) << 8) |
         ((g & 0xFC) << 3) |
         (b >> 3);
}

// Scale a colour towards black, keeping its hue. Used for the pressed state so
// a held button keeps its own colour instead of turning green.
uint16_t dimColour(uint16_t colour, uint8_t percent) {
  uint16_t r = (colour >> 11) & 0x1F;
  uint16_t g = (colour >> 5) & 0x3F;
  uint16_t b = colour & 0x1F;

  r = (r * percent) / 100;
  g = (g * percent) / 100;
  b = (b * percent) / 100;

  return (uint16_t)((r << 11) | (g << 5) | b);
}

uint16_t parseColour(const char *hex) {
  if (strlen(hex) != 6) return 0x3186;

  char part[3];
  part[2] = '\0';

  part[0] = hex[0];
  part[1] = hex[1];
  uint8_t r = strtol(part, NULL, 16);

  part[0] = hex[2];
  part[1] = hex[3];
  uint8_t g = strtol(part, NULL, 16);

  part[0] = hex[4];
  part[1] = hex[5];
  uint8_t b = strtol(part, NULL, 16);

  return rgb565(r, g, b);
}

void sendHidReport() {
  uint8_t report[4];
  report[0] = hidBits[0];
  report[1] = hidBits[1];
  report[2] = hidBits[2];
  report[3] = 0;

  HID().SendReport(0, report, sizeof(report));
}

void setHidButton(uint8_t id, bool pressed) {
  if (id >= HID_BUTTON_COUNT) return;

  uint8_t mask = (uint8_t)(1 << (id % 8));
  uint8_t *byte = &hidBits[id / 8];

  if (pressed) {
    *byte |= mask;
  } else {
    *byte &= (uint8_t)~mask;
  }

  sendHidReport();
}

void defaults() {
  for (uint8_t i = 0; i < BUTTONS_PER_PAGE; i++) {
    snprintf(buttons[i].label, sizeof(buttons[i].label),
             "Button %u", currentPage * BUTTONS_PER_PAGE + i + 1);
    buttons[i].colour = 0x3186;
    buttons[i].icon = 0;
    buttons[i].textColour = 0xFFFF;
    buttons[i].customText = false;
    buttons[i].action = 0;
    drawnActive[i] = false;
    drawnValid[i] = false;
  }
}

void sendReady() {
  Serial.print("READY|");
  Serial.print(FIRMWARE_VERSION);
  Serial.print("|");
  Serial.print((uint16_t)pageCount * BUTTONS_PER_PAGE);
  Serial.print("|");
  Serial.println(pageCount);
}

// Reports the HID report descriptor length the USB stack was handed. If this is
// 0 the host sees a HID interface with an empty descriptor and creates no
// IOHIDDevice, which is why games would see no controller.
void sendHidInfo() {
  Serial.print("HID|");
  Serial.print(HID().descriptorSize);
  Serial.print("|");
  Serial.println(HID().descriptor ? 1 : 0);
}

void drawHeader() {
  if (!displayOk) return;

  tft.fillRect(0, 0, SCREEN_W, HEADER_H, 0x10A2);

  tft.setFont(&FreeSansBold9pt7b);
  tft.setTextColor(0xFFFF);
  tft.setCursor(12, 20);
  tft.print("fw ");
  tft.print(FIRMWARE_VERSION);

  char pageText[8];
  snprintf(pageText, sizeof(pageText), "%u/%u",
           currentPage + 1, pageCount);

  int16_t bx, by;
  uint16_t bw, bh;
  tft.getTextBounds(pageText, 0, 0, &bx, &by, &bw, &bh);

  int pillW = bw + 20;
  int pillX = SCREEN_W - 12 - pillW;

  tft.fillRoundRect(pillX, 5, pillW, 18, 9, 0x2C69);
  tft.setTextColor(0xFFFF);
  tft.setCursor(pillX + 10 - bx, 19);
  tft.print(pageText);

  tft.setFont();
}

void getButtonPosition(uint8_t localIndex, int &x, int &y) {
  uint8_t column = localIndex % 2;
  uint8_t row = localIndex / 2;

  x = GRID_X + column * (BUTTON_W + BUTTON_GAP_X);
  y = GRID_Y + row * (BUTTON_H + BUTTON_GAP_Y);
}

void drawIcon(uint8_t code, int cx, int cy, uint16_t colour) {
  if (code == 0) return;

  switch (code) {
    case 1:  // speaker
      tft.fillRect(cx - 9, cy - 4, 5, 8, colour);
      tft.fillTriangle(cx - 4, cy - 4, cx - 4, cy + 4, cx + 2, cy - 9, colour);
      tft.fillTriangle(cx - 4, cy + 4, cx + 2, cy + 9, cx + 2, cy - 9, colour);
      tft.drawLine(cx + 5, cy - 4, cx + 5, cy + 4, colour);
      tft.drawLine(cx + 8, cy - 7, cx + 8, cy + 7, colour);
      break;

    case 2:  // microphone
      tft.fillRoundRect(cx - 3, cy - 9, 6, 11, 3, colour);
      tft.drawLine(cx - 7, cy - 1, cx - 7, cy + 2, colour);
      tft.drawLine(cx + 7, cy - 1, cx + 7, cy + 2, colour);
      tft.drawLine(cx - 7, cy + 2, cx + 7, cy + 2, colour);
      tft.drawLine(cx, cy + 2, cx, cy + 7, colour);
      tft.drawLine(cx - 4, cy + 8, cx + 4, cy + 8, colour);
      break;

    case 3:  // headphones
      tft.drawCircle(cx, cy, 9, colour);
      tft.fillRect(cx - 11, cy - 1, 22, 10, 0x0000);
      tft.fillRoundRect(cx - 11, cy - 1, 5, 10, 2, colour);
      tft.fillRoundRect(cx + 6, cy - 1, 5, 10, 2, colour);
      break;

    case 4:  // musical note
      tft.fillCircle(cx - 4, cy + 5, 4, colour);
      tft.drawLine(cx, cy + 5, cx, cy - 8, colour);
      tft.drawLine(cx, cy - 8, cx + 7, cy - 5, colour);
      break;

    case 5:  // gamepad
      tft.fillRoundRect(cx - 11, cy - 5, 22, 11, 4, colour);
      tft.drawLine(cx - 7, cy, cx - 3, cy, 0x0000);
      tft.drawLine(cx - 5, cy - 2, cx - 5, cy + 2, 0x0000);
      tft.fillCircle(cx + 5, cy - 1, 1, 0x0000);
      tft.fillCircle(cx + 8, cy + 2, 1, 0x0000);
      break;

    case 6:  // pause
      tft.fillRect(cx - 6, cy - 8, 4, 16, colour);
      tft.fillRect(cx + 2, cy - 8, 4, 16, colour);
      break;

    case 7:  // play
      tft.fillTriangle(cx - 5, cy - 8, cx - 5, cy + 8, cx + 8, cy, colour);
      break;

    default:
      break;
  }
}

// Defined with the slider further down. drawButton needs them so it does not
// paint over an open slider.
extern bool sliderOpen;
extern int8_t sliderButton;

void drawButton(uint8_t id, bool force = false) {
  if (!displayOk) return;
  if (id >= (uint16_t)pageCount * BUTTONS_PER_PAGE) return;

  uint8_t localIndex = id % BUTTONS_PER_PAGE;

  // The open slider owns its whole column, so nothing may paint over it.
  if (sliderOpen && sliderButton >= 0 &&
      localIndex % 2 == (sliderButton % BUTTONS_PER_PAGE) % 2) {
    return;
  }

  bool isActive = (activeButton == id);

  // Nothing changed on screen, so nothing to repaint.
  if (!force && drawnValid[localIndex] && drawnActive[localIndex] == isActive) {
    return;
  }

  drawnActive[localIndex] = isActive;
  drawnValid[localIndex] = true;

  int x, y;
  getButtonPosition(localIndex, x, y);

  uint16_t colour = buttons[localIndex].colour;
  uint16_t textColour = buttons[localIndex].customText ? buttons[localIndex].textColour : 0xFFFF;
  uint16_t border = 0xFFFF;

  if (isActive) {
    colour = dimColour(buttons[localIndex].colour, 55);
    border = 0x07E0;
  }

  tft.fillRoundRect(x, y, BUTTON_W, BUTTON_H, 8, colour);
  tft.drawRoundRect(x, y, BUTTON_W, BUTTON_H, 8, border);

  tft.setFont(&FreeSansBold9pt7b);
  tft.setTextColor(textColour);

  int16_t bx, by;
  uint16_t bw, bh;
  tft.getTextBounds(buttons[localIndex].label, 0, 0, &bx, &by, &bw, &bh);

  int iconWidth = buttons[localIndex].icon ? 26 : 0;
  int textX = x + (BUTTON_W - (bw + iconWidth)) / 2 - bx;
  int textY = y + (BUTTON_H - bh) / 2 - by;

  if (buttons[localIndex].icon) {
    drawIcon(buttons[localIndex].icon, textX + bx + 10, y + BUTTON_H / 2, textColour);
    textX += iconWidth;
  }

  tft.setCursor(textX, textY);
  tft.print(buttons[localIndex].label);

  tft.setFont();
}

void drawFooter() {
  if (!displayOk) return;

  tft.fillRect(0, FOOTER_Y, SCREEN_W, FOOTER_H, 0x0000);

  tft.setFont(&FreeSansBold9pt7b);
  tft.setTextColor(0xFFFF);

  // No previous chevron on page 1
  if (currentPage > 0) {
    tft.setCursor(14, 230);
    tft.print("<");
  }

  // No next chevron on the last page
  if (currentPage + 1 < pageCount) {
    tft.setCursor(298, 230);
    tft.print(">");
  }

  // At most seven dots are drawn, centred on the current page, so the row
  // stays inside the footer however many pages exist.
  int dotY = FOOTER_Y + 12;
  int spacing = 18;
  uint8_t visible = pageCount < 7 ? pageCount : 7;
  uint8_t first = 0;

  if (pageCount > visible) {
    first = currentPage > 3 ? currentPage - 3 : 0;
    if (first + visible > pageCount) first = pageCount - visible;
  }

  int startX = (SCREEN_W - (visible - 1) * spacing) / 2;

  for (uint8_t i = 0; i < visible; i++) {
    uint8_t page = first + i;
    int cx = startX + i * spacing;

    if (page == currentPage) {
      tft.fillCircle(cx, dotY, 4, 0x07E0);
    } else {
      tft.drawCircle(cx, dotY, 3, 0x7BEF);
    }
  }

  tft.setFont();
}

void drawPage() {
  if (!displayOk) return;

  // Clear button area to black
  tft.fillRect(0, HEADER_H, SCREEN_W,
               FOOTER_Y - HEADER_H, 0x0000);

  drawHeader();

  uint8_t first = currentPage * BUTTONS_PER_PAGE;

  for (uint8_t i = 0; i < BUTTONS_PER_PAGE; i++) {
    drawButton(first + i, true);
  }

  drawFooter();
}

void sendButtonEvent(uint8_t id, const char *eventName) {
  Serial.print("BTN|");
  Serial.print(id + 1);
  Serial.print("|");
  Serial.println(eventName);

  setHidButton(id, strcmp(eventName, "DOWN") == 0);
}

void releaseActiveButton() {
  if (activeButton < 0) return;

  uint8_t released = activeButton;
  activeButton = -1;

  sendButtonEvent(released, "UP");
  drawButton(released);
}

void applyCal(int rawX, int rawY, int &sx, int &sy) {
  int h = (cal.hAxis == 0) ? rawX : rawY;
  int v = (cal.hAxis == 0) ? rawY : rawX;

  long hSpan = (long)cal.hRight - cal.hLeft;
  long vSpan = (long)cal.vBottom - cal.vTop;

  if (hSpan == 0) hSpan = 1;
  if (vSpan == 0) vSpan = 1;

  sx = (int)(((long)(h - cal.hLeft) * (SCREEN_W - 1)) / hSpan);
  sy = (int)(((long)(v - cal.vTop) * (SCREEN_H - 1)) / vSpan);

  sx = constrain(sx, 0, SCREEN_W - 1);
  sy = constrain(sy, 0, SCREEN_H - 1);
}

bool readRaw(int &rx, int &ry, int &rz) {
  TSPoint p = ts.getPoint();

  // Restore display pins after reading touchscreen.
  pinMode(XM, OUTPUT);
  pinMode(YP, OUTPUT);

  rx = p.x;
  ry = p.y;
  rz = p.z;

  return p.z >= MIN_PRESSURE && p.z <= MAX_PRESSURE;
}

bool readTouch(int &x, int &y) {
  int rx, ry, rz;

  if (!readRaw(rx, ry, rz)) {
    return false;
  }

  applyCal(rx, ry, x, y);

  if (touchDebug && millis() - lastTouchReport > 100) {
    lastTouchReport = millis();
    Serial.print("T|");
    Serial.print(rx);
    Serial.print("|");
    Serial.print(ry);
    Serial.print("|");
    Serial.print(rz);
    Serial.print("|");
    Serial.print(x);
    Serial.print("|");
    Serial.println(y);
  }

  return true;
}

int getTouchedButton(int x, int y) {
  if (y < GRID_Y - TOUCH_SLOP || y >= FOOTER_Y) return -1;

  int best = -1;
  long bestDistance = -1;

  for (uint8_t i = 0; i < BUTTONS_PER_PAGE; i++) {
    int bx, by;
    getButtonPosition(i, bx, by);

    // Distance from the press to this button's rectangle, 0 when inside.
    long dx = 0;
    long dy = 0;

    if (x < bx) dx = bx - x;
    else if (x >= bx + BUTTON_W) dx = x - (bx + BUTTON_W - 1);

    if (y < by) dy = by - y;
    else if (y >= by + BUTTON_H) dy = y - (by + BUTTON_H - 1);

    long distance = dx + dy;

    if (bestDistance < 0 || distance < bestDistance) {
      bestDistance = distance;
      best = currentPage * BUTTONS_PER_PAGE + i;
    }
  }

  if (bestDistance > TOUCH_SLOP) return -1;

  return best;
}

void changePage(int direction) {
  int nextPage = currentPage + direction;

  if (nextPage < 0 || nextPage >= pageCount) {
    return;
  }

  releaseActiveButton();

  // An open slider owns its column, so it must be dismissed before the page
  // repaints. Otherwise drawPage paints over it while sliderOpen stays true and
  // the invisible slider swallows every touch.
  if (sliderOpen) closeSlider();

  currentPage = nextPage;
  loadPageIntoCache(currentPage);

  drawPage();

  Serial.print("PAGE|");
  Serial.println(currentPage + 1);
}

// Volume slider, drawn on the panel as a vertical sliding potentiometer.
// Opening it grows the pressed button to cover its whole column, hiding the
// buttons above and below until the slider is dismissed.
bool sliderOpen = false;
int8_t sliderButton = -1;
uint8_t sliderValue = 50;
int sliderAnchorY = 0;
bool sliderArmed = false;

#define SLIDER_PAD 8
#define SLIDER_ARM_PX 4

int sliderX = 0;
int sliderY = GRID_Y;
int sliderW = BUTTON_W;
int sliderH = FOOTER_Y - GRID_Y;

void sendVolume(uint8_t id, uint8_t percent) {
  Serial.print("VOL|");
  Serial.print(id + 1);
  Serial.print("|");
  Serial.println(percent);
}

// Last fill height painted, so a value change only repaints the band that
// actually moved instead of the whole column.
int sliderDrawnFill = -1;

void drawSliderChrome() {
  if (!displayOk || !sliderOpen) return;

  tft.fillRoundRect(sliderX, sliderY, sliderW, sliderH, 8, 0x1082);
  tft.drawRoundRect(sliderX, sliderY, sliderW, sliderH, 8, 0xFFFF);

  int trackX = sliderX + SLIDER_PAD;
  int trackY = sliderY + SLIDER_PAD;
  int trackW = sliderW - SLIDER_PAD * 2;
  int trackH = sliderH - SLIDER_PAD * 2;

  tft.fillRoundRect(trackX, trackY, trackW, trackH, 6, 0x0000);

  sliderDrawnFill = 0;
}

void drawSliderValue() {
  if (!displayOk || !sliderOpen) return;

  uint16_t accent = buttons[sliderButton % BUTTONS_PER_PAGE].colour;

  int trackX = sliderX + SLIDER_PAD + 2;
  int trackY = sliderY + SLIDER_PAD;
  int trackW = sliderW - SLIDER_PAD * 2 - 4;
  int trackH = sliderH - SLIDER_PAD * 2;

  int filled = (trackH * sliderValue) / 100;
  if (sliderDrawnFill < 0) sliderDrawnFill = 0;

  // Only the band between the old and new level is touched.
  if (filled > sliderDrawnFill) {
    tft.fillRect(trackX, trackY + trackH - filled,
                 trackW, filled - sliderDrawnFill, accent);
  } else if (filled < sliderDrawnFill) {
    tft.fillRect(trackX, trackY + trackH - sliderDrawnFill,
                 trackW, sliderDrawnFill - filled, 0x0000);
  }

  sliderDrawnFill = filled;

  char percentText[8];
  snprintf(percentText, sizeof(percentText), "%u%%", sliderValue);

  tft.setFont(&FreeSansBold9pt7b);

  int16_t bx, by;
  uint16_t bw, bh;
  tft.getTextBounds(percentText, 0, 0, &bx, &by, &bw, &bh);

  int badgeW = bw + 16;
  int badgeH = bh + 10;
  int badgeX = sliderX + (sliderW - badgeW) / 2;
  int badgeY = sliderY + (sliderH - badgeH) / 2;

  // Opaque badge, so the percentage overwrites itself with no clear-then-draw.
  tft.fillRoundRect(badgeX, badgeY, badgeW, badgeH, 6, 0x0000);
  tft.drawRoundRect(badgeX, badgeY, badgeW, badgeH, 6, 0xFFFF);

  tft.setTextColor(0xFFFF);
  tft.setCursor(badgeX + (badgeW - bw) / 2 - bx,
                badgeY + (badgeH - bh) / 2 - by);
  tft.print(percentText);

  tft.setFont();
}

void drawSlider() {
  if (!displayOk || !sliderOpen) return;

  drawSliderChrome();
  drawSliderValue();
}

// Repaint only the column the slider covered, so dismissing it does not
// flash the whole panel. drawButton refuses to paint a column owned by an
// open slider, so sliderOpen must already be false when this runs.
void redrawSliderColumn(int8_t id) {
  if (!displayOk || id < 0) return;

  uint8_t column = (id % BUTTONS_PER_PAGE) % 2;

  int x, y;
  getButtonPosition(column, x, y);

  tft.fillRect(x, GRID_Y, BUTTON_W, FOOTER_Y - GRID_Y, 0x0000);

  uint8_t first = currentPage * BUTTONS_PER_PAGE;

  for (uint8_t row = 0; row < BUTTONS_PER_PAGE / 2; row++) {
    uint8_t index = row * 2 + column;
    drawnValid[index] = false;
    drawButton(first + index, true);
  }
}

void closeSlider() {
  if (!sliderOpen) return;

  int8_t closed = sliderButton;

  if (closed >= 0) {
    volumes.level[closed] = sliderValue;
    saveVolumes();
  }

  sliderOpen = false;
  sliderButton = -1;
  sliderArmed = false;

  redrawSliderColumn(closed);
}

void openSlider(uint8_t id) {
  uint8_t localIndex = id % BUTTONS_PER_PAGE;

  int bx, by;
  getButtonPosition(localIndex, bx, by);

  sliderX = bx;
  sliderY = GRID_Y;
  sliderW = BUTTON_W;
  sliderH = FOOTER_Y - GRID_Y;

  sliderOpen = true;
  sliderButton = id;
  sliderArmed = false;
  sliderValue = volumes.level[id];

  drawSlider();
}

// Returns true when the touch was consumed by the slider.
bool handleSliderTouch(int x, int y) {
  if (!sliderOpen) return false;

  // A tap outside dismisses the slider and is consumed, so the buttons
  // underneath do not also fire. Once the finger is dragging, leaving the
  // panel clamps the level instead of closing, so sliding to 0% or 100%
  // does not dismiss the slider mid-gesture.
  bool inside = (x >= sliderX && x < sliderX + sliderW &&
                 y >= sliderY && y < sliderY + sliderH);

  if (!inside && !sliderArmed) {
    closeSlider();
    return true;
  }

  // Ignore the finger until it actually slides, so tapping the button does
  // not jump the level to wherever the tap landed.
  if (!sliderArmed) {
    if (abs(y - sliderAnchorY) < SLIDER_ARM_PX) {
      return true;
    }
    sliderArmed = true;
  }

  int trackY = sliderY + SLIDER_PAD;
  int trackH = sliderH - SLIDER_PAD * 2;

  // Top of the track is 100%, bottom is 0%.
  int value = ((long)(trackY + trackH - y) * 100) / trackH;
  value = constrain(value, 0, 100);

  if (value != sliderValue) {
    sliderValue = (uint8_t)value;
    volumes.level[sliderButton] = sliderValue;
    drawSliderValue();
    sendVolume(sliderButton, sliderValue);
  }

  return true;
}

void processTouch() {
  int x, y;
  bool touching = readTouch(x, y);

  static unsigned long releaseSince = 0;

  if (!touching) {
    // A lifted finger ends the gesture, so the next touch starts unarmed.
    // Without this, sliderArmed stays true after one drag and a later tap
    // outside can never dismiss the slider.
    sliderArmed = false;

    if (activeButton >= 0) {
      if (releaseSince == 0) {
        releaseSince = millis();
      } else if (millis() - releaseSince >= RELEASE_HOLD_MS) {
        releaseSince = 0;
        releaseActiveButton();
      }
    }

    return;
  }

  releaseSince = 0;

  // The slider owns the touch while it is open.
  if (handleSliderTouch(x, y)) {
    return;
  }

  // Navigation area
  if (y >= FOOTER_Y) {
    releaseActiveButton();

    static unsigned long lastNavigation = 0;

    if (millis() - lastNavigation > 250) {
      if (x < 100) changePage(-1);
      else if (x > 220) changePage(1);

      lastNavigation = millis();
    }

    return;
  }

  int touched = getTouchedButton(x, y);

  if (touched >= 0 && activeButton != touched) {
    releaseActiveButton();

    // Volume buttons open the on-panel slider instead of sending a
    // controller press, so the deck itself adjusts the level.
    if (buttons[touched % BUTTONS_PER_PAGE].action == 1) {
      sliderAnchorY = y;
      openSlider((uint8_t)touched);
      return;
    }

    activeButton = touched;
    sendButtonEvent(activeButton, "DOWN");
    drawButton(activeButton);
  }
}

void loadCalibration() {
  EEPROM.get(0, cal);

  if (cal.magic != CAL_MAGIC || cal.hAxis > 1) {
    cal.magic = CAL_MAGIC;
    cal.hAxis = 1;
    cal.hLeft = TS_LEFT;
    cal.hRight = TS_RIGHT;
    cal.vTop = TS_TOP;
    cal.vBottom = TS_BOTTOM;
  }
}

void saveCalibration() {
  EEPROM.put(0, cal);
}

void drawCrosshair(int x, int y) {
  tft.drawFastHLine(x - 10, y, 21, 0xF800);
  tft.drawFastVLine(x, y - 10, 21, 0xF800);
  tft.drawCircle(x, y, 6, 0xF800);
}

bool capturePoint(const char *prompt, int px, int py, int &rx, int &ry) {
  tft.fillScreen(0x0000);
  tft.setTextColor(0xFFFF);
  tft.setTextSize(1);
  tft.setCursor(10, 10);
  tft.print(prompt);
  drawCrosshair(px, py);

  unsigned long start = millis();

  while (millis() - start < 20000) {
    int x, y, z;

    if (!readRaw(x, y, z)) {
      delay(10);
      continue;
    }

    long sumX = x;
    long sumY = y;
    int samples = 1;

    for (int i = 0; i < 8; i++) {
      delay(15);
      int a, b, c;
      if (readRaw(a, b, c)) {
        sumX += a;
        sumY += b;
        samples++;
      }
    }

    rx = sumX / samples;
    ry = sumY / samples;

    unsigned long releaseStart = millis();
    while (millis() - releaseStart < 5000) {
      int a, b, c;
      if (!readRaw(a, b, c)) break;
      delay(10);
    }

    return true;
  }

  return false;
}

void calibrateGrid() {
  int r1x, r1y, r2x, r2y;

  int c1x = GRID_X + BUTTON_W / 2;
  int c1y = GRID_Y + BUTTON_H / 2;
  int c2x = GRID_X + BUTTON_W + BUTTON_GAP_X + BUTTON_W / 2;
  int c2y = GRID_Y + 2 * (BUTTON_H + BUTTON_GAP_Y) + BUTTON_H / 2;

  if (!capturePoint("Touch the CENTRE of button 1", c1x, c1y, r1x, r1y) ||
      !capturePoint("Touch the CENTRE of button 6", c2x, c2y, r2x, r2y)) {
    Serial.println("ERR|CAL|timeout");
    drawPage();
    return;
  }

  int h1 = (cal.hAxis == 0) ? r1x : r1y;
  int v1 = (cal.hAxis == 0) ? r1y : r1x;
  int h2 = (cal.hAxis == 0) ? r2x : r2y;
  int v2 = (cal.hAxis == 0) ? r2y : r2x;

  if (h1 == h2 || v1 == v2) {
    Serial.println("ERR|CAL|degenerate");
    drawPage();
    return;
  }

  float a = (float)(c2x - c1x) / (float)(h2 - h1);
  float b = (float)c1x - a * (float)h1;
  float c = (float)(c2y - c1y) / (float)(v2 - v1);
  float d = (float)c1y - c * (float)v1;

  if (a == 0.0f || c == 0.0f) {
    Serial.println("ERR|CAL|degenerate");
    drawPage();
    return;
  }

  cal.hLeft = (int)(-b / a);
  cal.hRight = cal.hLeft + (int)((SCREEN_W - 1) / a);
  cal.vTop = (int)(-d / c);
  cal.vBottom = cal.vTop + (int)((SCREEN_H - 1) / c);

  saveCalibration();

  Serial.print("CAL|");
  Serial.print(cal.hAxis);
  Serial.print("|");
  Serial.print(cal.hLeft);
  Serial.print("|");
  Serial.print(cal.hRight);
  Serial.print("|");
  Serial.print(cal.vTop);
  Serial.print("|");
  Serial.println(cal.vBottom);

  drawPage();
}

// strtok collapses consecutive delimiters, which shifts every field after an
// empty one. SET carries optional fields, so split on '|' preserving empties.
uint8_t splitFields(char *text, char **fields, uint8_t maxFields) {
  uint8_t count = 0;
  char *cursor = text;

  while (count < maxFields) {
    fields[count++] = cursor;

    char *bar = strchr(cursor, '|');

    if (bar == NULL) break;

    *bar = '\0';
    cursor = bar + 1;
  }

  return count;
}

void processCommand(char *line) {
  if (strncmp(line, "PAGE|", 5) == 0) {
    int page = atoi(line + 5);

    if (page >= 1 && page <= pageCount) {
      releaseActiveButton();
      if (sliderOpen) closeSlider();
      currentPage = page - 1;
      loadPageIntoCache(currentPage);
      drawPage();
      Serial.print("PAGE|");
      Serial.println(currentPage + 1);
    } else {
      Serial.println("ERR|PAGE|out of range");
    }
    return;
  }

  if (strncmp(line, "SET|", 4) == 0) {
    char *fields[7];
    uint8_t count = splitFields(line + 4, fields, 7);

    char *idText = count > 0 ? fields[0] : NULL;
    char *label = count > 1 ? fields[1] : NULL;
    char *colour = count > 2 ? fields[2] : NULL;
    char *iconCodeText = count > 4 ? fields[4] : NULL;
    char *textColourText = count > 5 ? fields[5] : NULL;
    char *actionText = count > 6 ? fields[6] : NULL;

    if (!idText || !label || !colour) {
      Serial.println("ERR|SET|malformed");
      return;
    }

    int id = atoi(idText) - 1;

    if (id < 0 || id >= (int)pageCount * BUTTONS_PER_PAGE) {
      Serial.println("ERR|SET|id out of range");
      return;
    }

    ButtonConfig record;
    loadButtonRecord((uint16_t)id, record);

    strncpy(record.label, label, sizeof(record.label) - 1);
    record.label[sizeof(record.label) - 1] = '\0';
    record.colour = parseColour(colour);
    record.icon = iconCodeText ? (uint8_t)atoi(iconCodeText) : 0;

    if (textColourText && strlen(textColourText) == 6) {
      record.textColour = parseColour(textColourText);
      record.customText = true;
    } else {
      record.customText = false;
    }

    record.action = actionText ? (uint8_t)atoi(actionText) : 0;

    saveButtonRecord((uint16_t)id, record);

    if (id / BUTTONS_PER_PAGE == currentPage) {
      buttons[id % BUTTONS_PER_PAGE] = record;
      drawButton(id, true);
    }

    Serial.print("ACK|SET|");
    Serial.println(id + 1);
    return;
  }

  if (strncmp(line, "PAGES|", 6) == 0) {
    int requested = atoi(line + 6);

    if (requested < 1 || requested > MAX_PAGES) {
      Serial.println("ERR|PAGES|out of range");
      return;
    }

    releaseActiveButton();
    if (sliderOpen) closeSlider();
    pageCount = (uint8_t)requested;
    savePageCount();

    if (currentPage >= pageCount) {
      currentPage = pageCount - 1;
    }

    loadPageIntoCache(currentPage);
    drawPage();

    Serial.print("PAGES|");
    Serial.println(pageCount);
    return;
  }

  if (strcmp(line, "INFO") == 0) {
    Serial.print("LCD_ID|0x");
    Serial.println(lcdId, HEX);
    Serial.print("FW|");
    Serial.println(FIRMWARE_VERSION);
    Serial.print("DISPLAY|");
    Serial.println(displayOk ? 1 : 0);
    Serial.print("CAL|");
    Serial.print(cal.hAxis);
    Serial.print("|");
    Serial.print(cal.hLeft);
    Serial.print("|");
    Serial.print(cal.hRight);
    Serial.print("|");
    Serial.print(cal.vTop);
    Serial.print("|");
    Serial.println(cal.vBottom);
    sendHidInfo();
    return;
  }

  if (strcmp(line, "HID?") == 0) {
    sendHidInfo();
    return;
  }

  // HIDTEST|<button>|<0|1> drives the gamepad report without a touch, so the
  // host side can be verified from a script.
  if (strncmp(line, "HIDTEST|", 8) == 0) {
    int id = atoi(line + 8);
    const char *sep = strchr(line + 8, '|');
    int state = sep ? atoi(sep + 1) : 0;

    if (id < 1 || id > HID_BUTTON_COUNT) {
      Serial.println("ERR|HIDTEST|out of range");
      return;
    }

    setHidButton((uint8_t)(id - 1), state != 0);
    Serial.print("HIDTEST|");
    Serial.print(id);
    Serial.print("|");
    Serial.println(state != 0 ? 1 : 0);
    return;
  }

  if (strcmp(line, "CAL?") == 0) {
    Serial.print("CAL|");
    Serial.print(cal.hAxis);
    Serial.print("|");
    Serial.print(cal.hLeft);
    Serial.print("|");
    Serial.print(cal.hRight);
    Serial.print("|");
    Serial.print(cal.vTop);
    Serial.print("|");
    Serial.println(cal.vBottom);
    return;
  }

  if (strncmp(line, "HIT|", 4) == 0) {
    char *bar = strchr(line + 4, '|');

    if (bar == NULL) {
      Serial.println("ERR|HIT|need x|y");
      return;
    }

    int hx = atoi(line + 4);
    int hy = atoi(bar + 1);

    int hit = getTouchedButton(hx, hy);

    Serial.print("HIT|");
    Serial.print(hx);
    Serial.print("|");
    Serial.print(hy);
    Serial.print("|");
    Serial.println(hit < 0 ? 0 : hit + 1);
    return;
  }

  if (strcmp(line, "CALGRID") == 0) {
    calibrateGrid();
    return;
  }

  if (strncmp(line, "CAL|", 4) == 0) {
    int values[4];
    uint8_t found = 0;
    char *cursor = line + 4;

    while (found < 4 && cursor != NULL) {
      values[found++] = atoi(cursor);
      char *bar = strchr(cursor, '|');
      cursor = bar ? bar + 1 : NULL;
    }

    if (found != 4) {
      Serial.println("ERR|CAL|need left|right|top|bottom");
      return;
    }

    cal.hLeft = values[0];
    cal.hRight = values[1];
    cal.vTop = values[2];
    cal.vBottom = values[3];

    Serial.print("CAL|");
    Serial.print(cal.hLeft);
    Serial.print("|");
    Serial.print(cal.hRight);
    Serial.print("|");
    Serial.print(cal.vTop);
    Serial.print("|");
    Serial.println(cal.vBottom);
    return;
  }

  if (strncmp(line, "VOLSET|", 7) == 0) {
    char *bar = strchr(line + 7, '|');

    if (bar == NULL) {
      Serial.println("ERR|VOLSET|need id|percent");
      return;
    }

    int id = atoi(line + 7) - 1;
    int percent = atoi(bar + 1);

    if (id < 0 || id >= (int)pageCount * BUTTONS_PER_PAGE) {
      Serial.println("ERR|VOLSET|id out of range");
      return;
    }

    sliderValue = (uint8_t)constrain(percent, 0, 100);
    volumes.level[id] = sliderValue;
    saveVolumes();

    if (sliderOpen && sliderButton == id) {
      drawSlider();
    }

    Serial.print("VOLSET|");
    Serial.print(id + 1);
    Serial.print("|");
    Serial.println(sliderValue);
    return;
  }

  if (strncmp(line, "SLIDEROPEN|", 11) == 0) {
    int id = atoi(line + 11) - 1;

    if (id < 0 || id >= (int)pageCount * BUTTONS_PER_PAGE) {
      Serial.println("ERR|SLIDEROPEN|id out of range");
      return;
    }

    openSlider((uint8_t)id);
    Serial.print("SLIDEROPEN|");
    Serial.println(id + 1);
    return;
  }

  if (strcmp(line, "ACT?") == 0) {
    Serial.print("ACTS");

    for (uint16_t i = 0; i < (uint16_t)pageCount * BUTTONS_PER_PAGE; i++) {
      ButtonConfig record;
      loadButtonRecord(i, record);
      Serial.print("|");
      Serial.print(record.action);
    }

    Serial.println();
    return;
  }

  if (strcmp(line, "VOL?") == 0) {
    Serial.print("VOLS");

    for (uint16_t i = 0; i < (uint16_t)pageCount * BUTTONS_PER_PAGE; i++) {
      Serial.print("|");
      Serial.print(volumes.level[i]);
    }

    Serial.println();
    return;
  }

  if (strcmp(line, "SLIDER?") == 0) {
    Serial.print("SLIDER|");
    Serial.print(sliderOpen ? 1 : 0);
    Serial.print("|");
    Serial.print(sliderX);
    Serial.print("|");
    Serial.print(sliderY);
    Serial.print("|");
    Serial.print(sliderW);
    Serial.print("|");
    Serial.print(sliderH);
    Serial.print("|");
    Serial.println(sliderValue);
    return;
  }

  if (strncmp(line, "VOLHIT|", 7) == 0) {
    char *bar = strchr(line + 7, '|');

    if (bar == NULL) {
      Serial.println("ERR|VOLHIT|need x|y");
      return;
    }

    int hx = atoi(line + 7);
    int hy = atoi(bar + 1);

    int trackY = sliderY + SLIDER_PAD;
    int trackH = sliderH - SLIDER_PAD * 2;

    int value = ((long)(trackY + trackH - hy) * 100) / trackH;
    value = constrain(value, 0, 100);

    Serial.print("VOLHIT|");
    Serial.print(hx);
    Serial.print("|");
    Serial.print(hy);
    Serial.print("|");
    Serial.println(value);
    return;
  }

  if (strncmp(line, "SLIDERSTATE", 11) == 0) {
    Serial.print("SLIDERSTATE|");
    Serial.print(sliderOpen ? 1 : 0);
    Serial.print("|");
    Serial.print(sliderArmed ? 1 : 0);
    Serial.print("|");
    Serial.print(sliderButton);
    Serial.print("|");
    Serial.println(sliderValue);
    return;
  }

  if (strcmp(line, "VOLCLOSE") == 0) {
    closeSlider();
    Serial.println("VOLCLOSE");
    return;
  }

  if (strncmp(line, "TOUCH|", 6) == 0) {
    touchDebug = atoi(line + 6) != 0;
    Serial.print("TOUCH|");
    Serial.println(touchDebug ? 1 : 0);
    return;
  }

  if (strcmp(line, "SYNC") == 0) {
    drawPage();
    sendReady();
    return;
  }

  if (strcmp(line, "PING") == 0) {
    Serial.print("PONG|");
    Serial.println(millis());
    return;
  }

  Serial.print("ERR|UNKNOWN|");
  Serial.println(line);
}

void processSerial() {
  while (Serial.available()) {
    char c = Serial.read();

    if (c == '\n') {
      serialBuffer[serialIndex] = '\0';

      if (!serialOverflow && serialIndex > 0) {
        processCommand(serialBuffer);
      } else if (serialOverflow) {
        // Say so rather than dropping the line silently, so a truncated
        // command is visible instead of looking like a dead device.
        Serial.println("ERR|OVERFLOW");
      }

      serialIndex = 0;
      serialOverflow = false;
    } else if (c != '\r') {
      if (serialIndex < SERIAL_BUFFER_SIZE - 1) {
        serialBuffer[serialIndex++] = c;
      } else {
        serialOverflow = true;
      }
    }
  }
}

void setup() {
  Serial.begin(115200);

  defaults();
  loadCalibration();
  loadVolumes();
  loadPageCount();
  loadPageIntoCache(currentPage);

  uint16_t id = tft.readID();
  lcdId = id;

  if (id == 0x0000 || id == 0xFFFF) {
    displayOk = false;
    Serial.println("LCD_ERROR|Controller not detected");
    sendReady();
    return;
  }

  Serial.print("LCD_ID|0x");
  Serial.println(id, HEX);

  tft.begin(id);
  tft.setRotation(1);

  drawPage();

  sendReady();
}

void loop() {
  processSerial();
  processTouch();
}
