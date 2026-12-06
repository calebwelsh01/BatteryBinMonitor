/** Code to take input from Raspberry Pi to change state of output pin 
  * which triggers 12V solenoid
  * A LOW state from Raspberry Pi triggers a HIGH state of Arduino
  * and vice versa
*/

const int LOOP_DELAY=1000;  // milliseconds
const int SOLENOID_TRIGGER_PIN=2;
const int RASPBERRY_PI_RCV_PIN=5;
bool SOLENOID_TRIGGER_LED_STATE=0;

void setup() {
  Serial.begin(115200);
  Serial.println(__FILE__);
  
  // Use Arduino onboard LED to display Solenoid state
  pinMode(LED_BUILTIN, OUTPUT);

  pinMode(SOLENOID_TRIGGER_PIN, OUTPUT);
  pinMode(RASPBERRY_PI_RCV_PIN, INPUT_PULLUP);

  // Set 
  digitalWrite(SOLENOID_TRIGGER_PIN, 0);

  Serial.print("SETUP RASPBERRY_PI_RCV_PIN: "); Serial.println(digitalRead(RASPBERRY_PI_RCV_PIN));
  Serial.print("SETUP SOLENOID_TRIGGER_PIN: "); Serial.println(digitalRead(SOLENOID_TRIGGER_PIN));

}

void loop() {
  bool input = digitalRead(RASPBERRY_PI_RCV_PIN); // This is HIGH normally, and LOW when a activate requested from the pi

  bool activate_solenoid_request = !input; // This will be true when a request to activate solenoid received

  if (activate_solenoid_request != digitalRead(SOLENOID_TRIGGER_PIN))
  {
    Serial.print("activate_solenoid_request changed to: "); Serial.println(activate_solenoid_request);

    digitalWrite(SOLENOID_TRIGGER_PIN, activate_solenoid_request);
    SOLENOID_TRIGGER_LED_STATE=activate_solenoid_request;
    digitalWrite(LED_BUILTIN,SOLENOID_TRIGGER_LED_STATE);
    Serial.print("Pin state SOLENOID_TRIGGER_PIN: "); Serial.println(digitalRead(SOLENOID_TRIGGER_PIN));

    delay(LOOP_DELAY);
  }
}


void toggle_test()
{

  digitalWrite(SOLENOID_TRIGGER_PIN, HIGH);
  Serial.print("Pin state: "); Serial.println(digitalRead(SOLENOID_TRIGGER_PIN));
  delay(2000);
  digitalWrite(SOLENOID_TRIGGER_PIN, LOW);
  Serial.print("Pin state: "); Serial.println(digitalRead(SOLENOID_TRIGGER_PIN));
  delay(2000);
}