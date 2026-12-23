#include <MCUFRIEND_kbv.h>
#include <Adafruit_GFX.h>
#include <TouchScreen.h>
#include <EEPROM.h>
#include <string.h>
#include <stdlib.h>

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

// Touch calibration.
// These are starting values, NOT verified calibration values.
// Run a touchscreen calibration example and replace them.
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

// Change these if your touch coordinates are reversed.
#define SWAP_XY false
#define INVERT_X true
#define INVERT_Y false

#define MIN_PRESSURE 10
#define MAX_PRESSURE 1000

// Presses landing in the gaps between buttons snap to the nearest button.
#define TOUCH_SLOP 4

#define HEADER_H 28
#define FOOTER_H 28
#define FOOTER_Y 211

#define BUTTON_W 150
#define BUTTON_H 55
#define BUTTON_GAP_X 6
#define BUTTON_GAP_Y 3

#define GRID_X 5
#define GRID_Y 33

#define BUTTON_COUNT 24
#define BUTTONS_PER_PAGE 6
#define PAGE_COUNT 4

#define FIRMWARE_VERSION "1.7.0"

// Longest accepted command line. Anything longer is discarded whole.
#define SERIAL_BUFFER_SIZE 80

struct ButtonConfig {
  char label[13];
  uint16_t colour;
};

ButtonConfig buttons[BUTTON_COUNT];

uint8_t currentPage = 0;
int8_t activeButton = -1;
bool displayOk = true;

// Last painted state per button, so a redraw only happens when it changes.
bool drawnActive[BUTTON_COUNT];
bool drawnValid[BUTTON_COUNT];

char serialBuffer[SERIAL_BUFFER_SIZE];
uint8_t serialIndex = 0;
bool serialOverflow = false;

uint16_t rgb565(uint8_t r, uint8_t g, uint8_t b) {
  return ((r & 0xF8) << 8) |
         ((g & 0xFC) << 3) |
         (b >> 3);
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

void defaults() {
  for (uint8_t i = 0; i < BUTTON_COUNT; i++) {
    snprintf(buttons[i].label, sizeof(buttons[i].label),
             "Button %u", i + 1);
    buttons[i].colour = 0x3186;
    drawnActive[i] = false;
    drawnValid[i] = false;
  }
}

void sendReady() {
  Serial.print("READY|");
  Serial.print(FIRMWARE_VERSION);
  Serial.print("|");
  Serial.print(BUTTON_COUNT);
  Serial.print("|");
  Serial.println(PAGE_COUNT);
}

void drawHeader() {
  if (!displayOk) return;

  tft.fillRect(0, 0, SCREEN_W, HEADER_H, 0x0841);

  tft.setTextColor(0xFFFF);
  tft.setTextSize(2);
  tft.setCursor(7, 6);
  tft.print("MacroDeck");

  tft.setTextSize(1);
  tft.setCursor(245, 10);
  tft.print("Page ");
  tft.print(currentPage + 1);
  tft.print("/4");
}

void getButtonPosition(uint8_t localIndex, int &x, int &y) {
  uint8_t column = localIndex % 2;
  uint8_t row = localIndex / 2;

  x = GRID_X + column * (BUTTON_W + BUTTON_GAP_X);
  y = GRID_Y + row * (BUTTON_H + BUTTON_GAP_Y);
}

void drawButton(uint8_t id, bool force = false) {
  if (!displayOk) return;
  if (id >= BUTTON_COUNT) return;

  bool isActive = (activeButton == id);

  // Nothing changed on screen, so nothing to repaint.
  if (!force && drawnValid[id] && drawnActive[id] == isActive) {
    return;
  }

  drawnActive[id] = isActive;
  drawnValid[id] = true;

  uint8_t localIndex = id % BUTTONS_PER_PAGE;

  int x, y;
  getButtonPosition(localIndex, x, y);

  uint16_t colour = buttons[id].colour;

  if (isActive) {
    colour = 0x07E0;
  }

  tft.fillRoundRect(x, y, BUTTON_W, BUTTON_H, 5, colour);
  tft.drawRoundRect(x, y, BUTTON_W, BUTTON_H, 5, 0xFFFF);

  tft.setTextColor(0xFFFF);
  tft.setTextSize(2);

  int16_t textWidth = strlen(buttons[id].label) * 12;
  int16_t textX = x + (BUTTON_W - textWidth) / 2;

  if (textX < x + 4) textX = x + 4;

  tft.setCursor(textX, y + 21);
  tft.print(buttons[id].label);
}

void drawFooter() {
  if (!displayOk) return;

  tft.fillRect(0, FOOTER_Y, SCREEN_W, FOOTER_H, 0x0000);

  tft.setTextColor(0xFFFF);
  tft.setTextSize(1);

  // No previous button on page 1
  if (currentPage > 0) {
    tft.setCursor(12, 222);
    tft.print("< PREV");
  }

  tft.setCursor(136, 222);
  tft.print("PAGE ");
  tft.print(currentPage + 1);

  // No next button on page 4
  if (currentPage < PAGE_COUNT - 1) {
    tft.setCursor(258, 222);
    tft.print("NEXT >");
  }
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

  if (nextPage < 0 || nextPage >= PAGE_COUNT) {
    return;
  }

  releaseActiveButton();

  currentPage = nextPage;

  drawPage();

  Serial.print("PAGE|");
  Serial.println(currentPage + 1);
}

void processTouch() {
  int x, y;
  bool touching = readTouch(x, y);

  if (!touching) {
    releaseActiveButton();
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

    activeButton = touched;
    sendButtonEvent(activeButton, "DOWN");
    drawButton(activeButton);
  }
}

void processCommand(char *line) {
  if (strncmp(line, "PAGE|", 5) == 0) {
    int page = atoi(line + 5);

    if (page >= 1 && page <= PAGE_COUNT) {
      releaseActiveButton();
      currentPage = page - 1;
      drawPage();
      Serial.print("PAGE|");
      Serial.println(currentPage + 1);
    } else {
      Serial.println("ERR|PAGE|out of range");
    }
    return;
  }

  if (strncmp(line, "SET|", 4) == 0) {
    char *idText = strtok(line + 4, "|");
    char *label = strtok(NULL, "|");
    char *colour = strtok(NULL, "|");

    if (!idText || !label || !colour) {
      Serial.println("ERR|SET|malformed");
      return;
    }

    int id = atoi(idText) - 1;

    if (id < 0 || id >= BUTTON_COUNT) {
      Serial.println("ERR|SET|id out of range");
      return;
    }

    strncpy(buttons[id].label, label,
            sizeof(buttons[id].label) - 1);

    buttons[id].label[sizeof(buttons[id].label) - 1] = '\0';
    buttons[id].colour = parseColour(colour);

    if (id / BUTTONS_PER_PAGE == currentPage) {
      drawButton(id, true);
    }

    Serial.print("ACK|SET|");
    Serial.println(id + 1);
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
    int hx = 0;
    int hy = 0;
    char *bar = strchr(line + 4, '|');

    if (bar == NULL) {
      Serial.println("ERR|HIT|need x|y");
      return;
    }

    hx = atoi(line + 4);
    hy = atoi(bar + 1);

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

  if (strcmp(line, "CALSTART") == 0) {
    calibrate();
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

  Serial.println("ERR|CMD|unknown");
}

void processSerial() {
  while (Serial.available()) {
    char c = Serial.read();

    if (c == '\n') {
      if (serialOverflow) {
        serialOverflow = false;
      } else {
        serialBuffer[serialIndex] = '\0';
        if (serialIndex > 0) {
          processCommand(serialBuffer);
        }
      }
      serialIndex = 0;
      continue;
    }

    if (c == '\r') {
      continue;
    }

    if (serialIndex >= SERIAL_BUFFER_SIZE - 1) {
      // Discard the whole line rather than executing a truncated command.
      serialOverflow = true;
      serialIndex = 0;
      continue;
    }

    serialBuffer[serialIndex++] = c;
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

void calibrate() {
  int tlX, tlY, trX, trY, brX, brY, blX, blY;

  if (!capturePoint("Touch the TOP LEFT corner", 6, 6, tlX, tlY) ||
      !capturePoint("Touch the TOP RIGHT corner", SCREEN_W - 7, 6, trX, trY) ||
      !capturePoint("Touch the BOTTOM RIGHT corner", SCREEN_W - 7, SCREEN_H - 7, brX, brY) ||
      !capturePoint("Touch the BOTTOM LEFT corner", 6, SCREEN_H - 7, blX, blY)) {
    Serial.println("ERR|CAL|timeout");
    drawPage();
    return;
  }

  cal.magic = CAL_MAGIC;
  cal.hAxis = (abs(tlX - trX) >= abs(tlY - trY)) ? 0 : 1;
  cal.hLeft = (cal.hAxis == 0) ? tlX : tlY;
  cal.hRight = (cal.hAxis == 0) ? trX : trY;
  cal.vTop = (cal.hAxis == 0) ? tlY : tlX;
  cal.vBottom = (cal.hAxis == 0) ? blY : blX;

  saveCalibration();

  Serial.print("CAL|");
  Serial.print(cal.hLeft);
  Serial.print("|");
  Serial.print(cal.hRight);
  Serial.print("|");
  Serial.print(cal.vTop);
  Serial.print("|");
  Serial.println(cal.vBottom);

  drawPage();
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

void setup() {
  Serial.begin(115200);

  defaults();

  uint16_t controllerID = tft.readID();

  Serial.print("LCD_ID|0x");
  Serial.println(controllerID, HEX);

  if (controllerID == 0xD3D3 || controllerID == 0x0000) {
    displayOk = false;
    Serial.println("LCD_ERROR|Controller not detected");
    sendReady();
    return;
  }

  tft.begin(controllerID);
  tft.setRotation(1);

  loadCalibration();

  drawPage();

  sendReady();
}

void loop() {
  processSerial();
  processTouch();
}
