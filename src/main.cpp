#include <Arduino.h>

// =====================================================
// LORA UART
// =====================================================

HardwareSerial LoRaSerial(2);

// =====================================================
// DEVICE CONFIGURATION
// =====================================================

#ifndef NETWORK_ID
#define NETWORK_ID 10
#endif

int myAddress = 0;
int destinationAddress = -1;

// =====================================================
// RYLR998 UART
// =====================================================

const int LORA_RX = 16;
const int LORA_TX = 17;

// =====================================================
// LED PINS
// =====================================================

const int RED_LED = 32;
const int GREEN_LED = 33;
const int YELLOW_LED = 25;

// =====================================================
// BUTTON PINS
// =====================================================

const int BUTTON1 = 18;
const int BUTTON2 = 19;
const int BUTTON3 = 21;
const int BUTTON4 = 22;

// =====================================================
// ACK / RETRY SETTINGS
// =====================================================

const int MAX_RETRIES = 3;
const unsigned long ACK_TIMEOUT = 3000;
const unsigned int MAX_LORA_RESPONSE_LENGTH = 512;
const int MAX_RADIO_PAYLOAD_LENGTH = 240;

// =====================================================
// LED TIMING
// =====================================================

const unsigned long LED_FLASH_TIME = 500;

// =====================================================
// BUTTON DEBOUNCE
// =====================================================

const unsigned long DEBOUNCE_TIME = 50;

// =====================================================
// MESSAGE QUEUE
// =====================================================

const int QUEUE_SIZE = 8;

struct QueuedMessage {
  int id;
  int destination;
  String message;
};

QueuedMessage messageQueue[QUEUE_SIZE];

int queueHead = 0;
int queueTail = 0;
int queueCount = 0;

// =====================================================
// MESSAGE ID
// =====================================================

int nextMessageID = 0;

// =====================================================
// ACTIVE MESSAGE
// =====================================================

bool waitingForAck = false;

int activeMessageID = -1;

int activeDestinationAddress = -1;

String activeMessage = "";

int retryCount = 0;

unsigned long sendTime = 0;

// =====================================================
// DUPLICATE PROTECTION
// =====================================================

int lastReceivedSender = -1;
int lastReceivedMessageID = -1;

// =====================================================
// SERIAL VARIABLES
// =====================================================

String userMessage = "";
String loraResponse = "";
bool discardingLoRaResponse = false;

// =====================================================
// LED TIMER VARIABLES
// =====================================================

unsigned long greenLedStart = 0;
unsigned long yellowLedStart = 0;

bool greenLedActive = false;
bool yellowLedActive = false;

// =====================================================
// BUTTON STATE VARIABLES
// =====================================================


bool lastButton1State = HIGH;
bool lastButton2State = HIGH;
bool lastButton3State = HIGH;
bool lastButton4State = HIGH;

unsigned long lastButton1Time = 0;
unsigned long lastButton2Time = 0;
unsigned long lastButton3Time = 0;
unsigned long lastButton4Time = 0;

// =====================================================
// FUNCTION PROTOTYPES
// =====================================================

void checkButtons();

bool queueMessage(String message);

void startNextMessage();

void sendActiveMessage();

void removeCurrentMessage();

void processLoRaResponse(String response);

void parseReceivedMessage(String response);

void sendACK(String destination, String id);

void configureLoRaModule();

uint16_t radioAddressFromEfuseMac(uint64_t mac);

void processSerialLine(String line);

void printMessagePanel(const char *heading, const String &message);

// =====================================================
// SETUP
// =====================================================

void setup() {

  Serial.begin(115200);

  // -------------------------------------------------
  // LEDs
  // -------------------------------------------------

  pinMode(RED_LED, OUTPUT);
  pinMode(GREEN_LED, OUTPUT);
  pinMode(YELLOW_LED, OUTPUT);

  digitalWrite(RED_LED, LOW);
  digitalWrite(GREEN_LED, LOW);
  digitalWrite(YELLOW_LED, LOW);

  // -------------------------------------------------
  // Buttons
  // -------------------------------------------------

  pinMode(BUTTON1, INPUT_PULLUP);
  pinMode(BUTTON2, INPUT_PULLUP);
  pinMode(BUTTON3, INPUT_PULLUP);
  pinMode(BUTTON4, INPUT_PULLUP);

  // -------------------------------------------------
  // LoRa UART
  // -------------------------------------------------

  LoRaSerial.begin(
    115200,
    SERIAL_8N1,
    LORA_RX,
    LORA_TX
  );

  myAddress = radioAddressFromEfuseMac(ESP.getEfuseMac());

  delay(1000);
  configureLoRaModule();

  // -------------------------------------------------
  // Startup information
  // -------------------------------------------------

  Serial.println();
  Serial.println("================================");
  Serial.println("   LoRa Messaging System");
  Serial.println("       UNIVERSAL NODE");
  Serial.println("================================");

  Serial.print("My Address: ");
  Serial.println(myAddress);

  Serial.println("Type the recipient's radio address using digits only.");
  Serial.println("Then type a message on the next line.");

  Serial.println();

  Serial.println("Ready.");
  Serial.println();
}

// =====================================================
// LORA MODULE CONFIGURATION
// =====================================================

void configureLoRaModule() {

  LoRaSerial.print("AT+ADDRESS=");
  LoRaSerial.print(myAddress);
  LoRaSerial.print("\r\n");
  delay(200);

  LoRaSerial.print("AT+NETWORKID=");
  LoRaSerial.print(NETWORK_ID);
  LoRaSerial.print("\r\n");
  delay(200);
}


// =====================================================
// MAIN LOOP
// =====================================================

void loop() {

  // -------------------------------------------------
  // Check physical buttons
  // -------------------------------------------------

  checkButtons();

  // -------------------------------------------------
  // Check Serial Monitor input
  // -------------------------------------------------

  while (Serial.available()) {

    char c = Serial.read();

    if (c == '\n' || c == '\r') {

      if (userMessage.length() > 0) {

        Serial.println();
        processSerialLine(userMessage);

        userMessage = "";
      }

    } else if (c == '\b' || c == 127) {

      if (userMessage.length() > 0) {

        userMessage.remove(userMessage.length() - 1);
        Serial.print("\b \b");
      }

    } else {

      userMessage += c;
      Serial.write(c);
    }
  }

  // -------------------------------------------------
  // Check RYLR998
  // -------------------------------------------------

  while (LoRaSerial.available()) {

    char c = LoRaSerial.read();

    if (c == '\n') {

      if (!discardingLoRaResponse && loraResponse.length() > 0) {
        processLoRaResponse(loraResponse);
      }

      loraResponse = "";
      discardingLoRaResponse = false;
    } else if (!discardingLoRaResponse) {
      if (loraResponse.length() < MAX_LORA_RESPONSE_LENGTH) {
        loraResponse += c;
      } else {
        loraResponse = "";
        discardingLoRaResponse = true;
        Serial.println("Oversized LoRa response discarded.");
      }
    }
  }

  // -------------------------------------------------
  // ACK timeout
  // -------------------------------------------------

  if (waitingForAck) {

    if (millis() - sendTime >= ACK_TIMEOUT) {

      if (retryCount < MAX_RETRIES) {

        retryCount++;

        Serial.println();
        Serial.print("ACK timeout. Retry ");
        Serial.print(retryCount);
        Serial.print("/");
        Serial.println(MAX_RETRIES);

        sendActiveMessage();

      } else {

        Serial.println();
        Serial.println("================================");
        Serial.println("       DELIVERY FAILED");
        Serial.println("================================");

        Serial.print("Message ID: ");
        Serial.println(activeMessageID);

        Serial.print("Message: ");
        Serial.println(activeMessage);

        Serial.println("================================");
        Serial.println();

        digitalWrite(RED_LED, LOW);

        waitingForAck = false;

        removeCurrentMessage();

        startNextMessage();
      }
    }
  }

  // -------------------------------------------------
  // Green LED timer
  // -------------------------------------------------

  if (greenLedActive) {

    if (millis() - greenLedStart >= LED_FLASH_TIME) {

      digitalWrite(GREEN_LED, LOW);

      greenLedActive = false;
    }
  }

  // -------------------------------------------------
  // Yellow LED timer
  // -------------------------------------------------

  if (yellowLedActive) {

    if (millis() - yellowLedStart >= LED_FLASH_TIME) {

      digitalWrite(YELLOW_LED, LOW);

      yellowLedActive = false;
    }
  }
}


// =====================================================
// MESSAGE QUEUE
// =====================================================

bool queueMessage(String message) {

  if (destinationAddress < 1 || destinationAddress > 65535) {
    Serial.println("Enter the recipient's radio address before sending.");
    return false;
  }

  if (destinationAddress == myAddress) {
    Serial.println("Cannot send a message to this node's own address.");
    return false;
  }

  // -------------------------------------------------
  // Check if queue is full
  // -------------------------------------------------

  if (queueCount >= QUEUE_SIZE) {

    Serial.println();
    Serial.println("================================");
    Serial.println("         QUEUE FULL");
    Serial.println("================================");

    Serial.println(
      "Message was NOT added."
    );

    Serial.println("================================");
    Serial.println();

    return false;
  }

  // -------------------------------------------------
  // Generate message ID
  // -------------------------------------------------

  nextMessageID++;

  if (nextMessageID > 9999) {

    nextMessageID = 1;
  }

  // -------------------------------------------------
  // Add message
  // -------------------------------------------------

  messageQueue[queueTail].id =
    nextMessageID;

  messageQueue[queueTail].destination =
    destinationAddress;

  messageQueue[queueTail].message =
    message;

  queueTail++;

  if (queueTail >= QUEUE_SIZE) {

    queueTail = 0;
  }

  queueCount++;

  // -------------------------------------------------
  // Display queue information
  // -------------------------------------------------

  Serial.println();
  Serial.println("================================");
  Serial.println("        MESSAGE QUEUED");
  Serial.println("================================");

  Serial.print("Message ID: ");
  Serial.println(nextMessageID);

  Serial.print("Message: ");
  Serial.println(message);

  Serial.print("Queue Size: ");
  Serial.print(queueCount);
  Serial.print("/");
  Serial.println(QUEUE_SIZE);

  Serial.println("================================");
  Serial.println();

  // -------------------------------------------------
  // If nothing is currently being transmitted,
  // start this message immediately.
  // -------------------------------------------------

  if (!waitingForAck) {

    startNextMessage();
  }

  return true;
}


// =====================================================
// START NEXT MESSAGE
// =====================================================

void startNextMessage() {

  // -------------------------------------------------
  // Nothing in queue
  // -------------------------------------------------

  if (queueCount == 0) {

    waitingForAck = false;

    digitalWrite(RED_LED, LOW);

    return;
  }

  // -------------------------------------------------
  // Already transmitting
  // -------------------------------------------------

  if (waitingForAck) {

    return;
  }

  // -------------------------------------------------
  // Load queue head
  // -------------------------------------------------

  activeMessageID =
    messageQueue[queueHead].id;

  activeDestinationAddress =
    messageQueue[queueHead].destination;

  activeMessage =
    messageQueue[queueHead].message;

  retryCount = 0;

  waitingForAck = true;

  // -------------------------------------------------
  // RED = transmission active
  // -------------------------------------------------

  digitalWrite(RED_LED, HIGH);

  Serial.println();
  Serial.println("================================");
  Serial.println("        SENDING MESSAGE");
  Serial.println("================================");

  Serial.print("Message ID: ");
  Serial.println(activeMessageID);

  Serial.print("To: ");
  Serial.println(activeDestinationAddress);

  Serial.print("Message: ");
  Serial.println(activeMessage);

  Serial.print("Queue Remaining: ");
  Serial.println(queueCount);

  Serial.println("================================");
  Serial.println();

  sendActiveMessage();
}


// =====================================================
// SEND ACTIVE MESSAGE
// =====================================================

void sendActiveMessage() {

  String payload =
    "MSG|" +
    String(activeMessageID) +
    "|" +
    activeMessage;

  int payloadLength =
    payload.length();

  String command =
    "AT+SEND=" +
    String(activeDestinationAddress) +
    "," +
    String(payloadLength) +
    "," +
    payload;

  Serial.println();

  Serial.print("Sending: ");
  Serial.println(command);

  LoRaSerial.print(command);
  LoRaSerial.print("\r\n");

  sendTime = millis();
}


// =====================================================
// REMOVE CURRENT MESSAGE
// =====================================================

void removeCurrentMessage() {

  if (queueCount == 0) {

    return;
  }

  // -------------------------------------------------
  // Move queue head forward
  // -------------------------------------------------

  queueHead++;

  if (queueHead >= QUEUE_SIZE) {

    queueHead = 0;
  }

  queueCount--;

  // -------------------------------------------------
  // Clear active message
  // -------------------------------------------------

  activeMessageID = -1;

  activeDestinationAddress = -1;

  activeMessage = "";

  retryCount = 0;
}


// =====================================================
// PROCESS RYLR RESPONSE
// =====================================================

void processLoRaResponse(String response) {

  response.trim();

  if (response.length() == 0) {

    return;
  }

  if (response.startsWith("+RCV=")) {
    parseReceivedMessage(response);
    return;
  }

  Serial.print("RYLR: ");
  Serial.println(response);
}


// =====================================================
// PARSE RECEIVED MESSAGE
// =====================================================

void parseReceivedMessage(String response) {

  String data =
    response.substring(5);

  int comma1 =
    data.indexOf(',');

  if (comma1 == -1) return;

  int comma2 =
    data.indexOf(',', comma1 + 1);

  if (comma2 == -1) return;

  String sender =
    data.substring(0, comma1);

  String lengthText =
    data.substring(
      comma1 + 1,
      comma2
    );

  if (lengthText.length() == 0 || lengthText.length() > 3) return;
  for (unsigned int i = 0; i < lengthText.length(); i++) {
    if (lengthText[i] < '0' || lengthText[i] > '9') return;
  }

  int payloadLength = lengthText.toInt();
  if (payloadLength < 0 || payloadLength > MAX_RADIO_PAYLOAD_LENGTH) return;

  int payloadStart = comma2 + 1;
  int payloadEnd = payloadStart + payloadLength;
  if (payloadEnd >= data.length() || data[payloadEnd] != ',') return;

  String message =
    data.substring(
      payloadStart,
      payloadEnd
    );

  int rssiStart = payloadEnd + 1;
  int rssiEnd = data.indexOf(',', rssiStart);
  if (rssiEnd == -1) return;

  String rssi =
    data.substring(
      rssiStart,
      rssiEnd
    );

  String snr =
    data.substring(
      rssiEnd + 1
    );

  // =================================================
  // ACK RECEIVED
  // =================================================

  if (message.startsWith("ACK|")) {

    int receivedID =
      message.substring(4).toInt();

    // ------------------------------------------------
    // Make sure ACK belongs to current message
    // ------------------------------------------------

    if (
      waitingForAck &&
      receivedID == activeMessageID &&
      sender.toInt() == activeDestinationAddress
    ) {

      Serial.println();
      Serial.println("*************** MESSAGE DELIVERED ***************");
      Serial.print("ID: ");
      Serial.print(receivedID);
      Serial.print(" | Recipient: ");
      Serial.print(sender);
      Serial.print(" | RSSI: ");
      Serial.print(rssi);
      Serial.print(" dBm | SNR: ");
      Serial.println(snr);
      Serial.println();

      // ------------------------------------------------
      // Stop current transmission state
      // ------------------------------------------------

      waitingForAck = false;

      digitalWrite(RED_LED, LOW);

      // ------------------------------------------------
      // Yellow LED = delivered
      // ------------------------------------------------

      digitalWrite(YELLOW_LED, HIGH);

      yellowLedStart = millis();

      yellowLedActive = true;

      // ------------------------------------------------
      // Remove completed message
      // ------------------------------------------------

      removeCurrentMessage();

      // ------------------------------------------------
      // Start next queued message
      // ------------------------------------------------

      startNextMessage();
    }

    return;
  }

  // =================================================
  // NORMAL MESSAGE
  // =================================================

  if (message.startsWith("MSG|")) {

    String content =
      message.substring(4);

    int separator =
      content.indexOf('|');

    if (separator == -1) {

      Serial.println(
        "Invalid MSG packet."
      );

      return;
    }

    String receivedID =
      content.substring(
        0,
        separator
      );

    String actualMessage =
      content.substring(
        separator + 1
      );

    int receivedMessageID =
      receivedID.toInt();

    int senderAddress =
      sender.toInt();

    // =================================================
    // DUPLICATE CHECK
    // =================================================

    if (
      senderAddress == lastReceivedSender &&
      receivedMessageID == lastReceivedMessageID
    ) {

      Serial.println();
      Serial.println("================================");
      Serial.println("       DUPLICATE MESSAGE");
      Serial.println("================================");

      Serial.print("From: ");
      Serial.println(sender);

      Serial.print("Message ID: ");
      Serial.println(receivedMessageID);

      Serial.println(
        "Message will NOT be displayed again."
      );

      Serial.println(
        "Sending ACK again..."
      );

      Serial.println("================================");
      Serial.println();

      sendACK(
        sender,
        receivedID
      );

      return;
    }

    // =================================================
    // SAVE MESSAGE ID
    // =================================================

    lastReceivedSender =
      senderAddress;

    lastReceivedMessageID =
      receivedMessageID;

    // =================================================
    // DISPLAY MESSAGE
    // =================================================

    printMessagePanel("INCOMING MESSAGE", actualMessage);
    Serial.println("DETAILS");
    Serial.print("From: ");
    Serial.print(sender);
    Serial.print(" | ID: ");
    Serial.println(receivedID);
    Serial.print("RSSI: ");
    Serial.print(rssi);
    Serial.print(" dBm | SNR: ");
    Serial.println(snr);
    Serial.println();

    // =================================================
    // GREEN LED
    // =================================================

    digitalWrite(GREEN_LED, HIGH);

    greenLedStart = millis();

    greenLedActive = true;

    // =================================================
    // SEND ACK
    // =================================================

    sendACK(
      sender,
      receivedID
    );
  }
}


// =====================================================
// SEND ACK
// =====================================================

void sendACK(
  String destination,
  String id
) {

  String payload =
    "ACK|" + id;

  int length =
    payload.length();

  String command =
    "AT+SEND=" +
    destination +
    "," +
    String(length) +
    "," +
    payload;

  Serial.println();

  Serial.print("Sending ACK: ");
  Serial.println(command);

  LoRaSerial.print(command);
  LoRaSerial.print("\r\n");
}

void printMessagePanel(const char *heading, const String &message) {
  const unsigned int lineWidth = 48;

  Serial.println();
  Serial.println("+--------------------------------------------------+");
  Serial.print("| ");
  Serial.println(heading);
  Serial.println("+--------------------------------------------------+");

  if (message.length() == 0) {
    Serial.println("| (empty message)");
  } else {
    for (unsigned int offset = 0; offset < message.length(); offset += lineWidth) {
      unsigned int end = offset + lineWidth;
      if (end > message.length()) {
        end = message.length();
      }

      Serial.print("| ");
      for (unsigned int i = offset; i < end; i++) {
        Serial.write(message[i]);
      }
      Serial.println();
    }
  }

  Serial.println("+--------------------------------------------------+");
}

// =====================================================
// UNIVERSAL NODE ADDRESSING
// =====================================================

uint16_t radioAddressFromEfuseMac(uint64_t mac) {
  uint32_t foldedMac =
    (uint32_t)mac ^
    (uint32_t)(mac >> 16) ^
    (uint32_t)(mac >> 32);

  return (uint16_t)(foldedMac % 65535U) + 1U;
}

void processSerialLine(String line) {
  String addressText = line;
  bool isNumericAddress = addressText.length() > 0;

  if (line.startsWith("TO|")) {
    addressText = line.substring(3);
    isNumericAddress = true;
  } else {
    for (unsigned int i = 0; i < addressText.length(); i++) {
      if (addressText[i] < '0' || addressText[i] > '9') {
        isNumericAddress = false;
        break;
      }
    }
  }

  if (isNumericAddress) {
    if (addressText.length() == 0 || addressText.length() > 5) {
      Serial.println("Invalid radio address. Enter a number from 1 to 65535.");
      return;
    }

    for (unsigned int i = 0; i < addressText.length(); i++) {
      if (addressText[i] < '0' || addressText[i] > '9') {
        Serial.println("Invalid radio address. Enter a number from 1 to 65535.");
        return;
      }
    }

    int selectedAddress = addressText.toInt();

    if (selectedAddress < 1 || selectedAddress > 65535) {
      Serial.println("Invalid radio address. Enter a number from 1 to 65535.");
      return;
    }

    if (selectedAddress == myAddress) {
      Serial.println("Cannot select this node's own address.");
      return;
    }

    destinationAddress = selectedAddress;
    Serial.print("Recipient set to address ");
    Serial.println(destinationAddress);
    return;
  }

  if (line == "INFO") {
    Serial.print("This node address: ");
    Serial.println(myAddress);
    Serial.print("Recipient address: ");
    if (destinationAddress < 1) {
      Serial.println("not selected");
    } else {
      Serial.println(destinationAddress);
    }
    return;
  }

  queueMessage(line);
}


// =====================================================
// BUTTON HANDLING
// =====================================================

void checkButtons() {

  bool button1 =
    digitalRead(BUTTON1);

  bool button2 =
    digitalRead(BUTTON2);

  bool button3 =
    digitalRead(BUTTON3);

  bool button4 =
    digitalRead(BUTTON4);


  // =================================================
  // BUTTON 1
  // =================================================

  if (
    button1 == LOW &&
    lastButton1State == HIGH &&
    millis() - lastButton1Time > DEBOUNCE_TIME
  ) {

    lastButton1Time = millis();

    Serial.println();
    Serial.println("BUTTON 1 PRESSED");

    queueMessage(
      "BUTTON 1 PRESSED"
    );
  }


  // =================================================
  // BUTTON 2
  // =================================================

  if (
    button2 == LOW &&
    lastButton2State == HIGH &&
    millis() - lastButton2Time > DEBOUNCE_TIME
  ) {

    lastButton2Time = millis();

    Serial.println();
    Serial.println("BUTTON 2 PRESSED");

    queueMessage(
      "BUTTON 2 PRESSED"
    );
  }


  // =================================================
  // BUTTON 3
  // =================================================

  if (
    button3 == LOW &&
    lastButton3State == HIGH &&
    millis() - lastButton3Time > DEBOUNCE_TIME
  ) {

    lastButton3Time = millis();

    Serial.println();
    Serial.println("BUTTON 3 PRESSED");

    queueMessage(
      "BUTTON 3 PRESSED"
    );
  }


  // =================================================
  // BUTTON 4
  // =================================================

  if (
    button4 == LOW &&
    lastButton4State == HIGH &&
    millis() - lastButton4Time > DEBOUNCE_TIME
  ) {

    lastButton4Time = millis();

    Serial.println();
    Serial.println("BUTTON 4 PRESSED");

    queueMessage(
      "BUTTON 4 PRESSED"
    );
  }


  // =================================================
  // SAVE BUTTON STATES
  // =================================================

  lastButton1State = button1;
  lastButton2State = button2;
  lastButton3State = button3;
  lastButton4State = button4;
}