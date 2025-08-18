import requests
import sys
import json
import time
import asyncio
import websockets
from datetime import datetime

class CryptoSignalAPITester:
    def __init__(self, base_url="https://btc-signal-tracker.preview.emergentagent.com"):
        self.base_url = base_url
        self.tests_run = 0
        self.tests_passed = 0
        self.test_results = []

    def log_test(self, name, success, details=""):
        """Log test results"""
        self.tests_run += 1
        if success:
            self.tests_passed += 1
            print(f"✅ {name} - PASSED")
        else:
            print(f"❌ {name} - FAILED: {details}")
        
        self.test_results.append({
            'name': name,
            'success': success,
            'details': details,
            'timestamp': datetime.now().isoformat()
        })

    def test_root_endpoint(self):
        """Test GET /api/ endpoint"""
        try:
            response = requests.get(f"{self.base_url}/api/", timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if 'message' in data and 'Crypto Trend Analyzer API' in data['message']:
                    self.log_test("Root API Endpoint", True, f"Response: {data}")
                    return True
                else:
                    self.log_test("Root API Endpoint", False, f"Unexpected response format: {data}")
                    return False
            else:
                self.log_test("Root API Endpoint", False, f"Status code: {response.status_code}")
                return False
                
        except Exception as e:
            self.log_test("Root API Endpoint", False, f"Exception: {str(e)}")
            return False

    def test_market_data_btc(self):
        """Test GET /api/market-data/BTCUSDT endpoint"""
        try:
            response = requests.get(f"{self.base_url}/api/market-data/BTCUSDT", timeout=15)
            
            if response.status_code == 200:
                data = response.json()
                
                # Check if we have the expected structure
                required_fields = ['symbol', 'current_price', 'candle_data']
                missing_fields = [field for field in required_fields if field not in data]
                
                if missing_fields:
                    self.log_test("BTC Market Data", False, f"Missing fields: {missing_fields}")
                    return False
                
                # Validate data types and values
                if data['symbol'] != 'BTCUSDT':
                    self.log_test("BTC Market Data", False, f"Wrong symbol: {data['symbol']}")
                    return False
                
                if not isinstance(data['current_price'], (int, float)) or data['current_price'] <= 0:
                    self.log_test("BTC Market Data", False, f"Invalid current_price: {data['current_price']}")
                    return False
                
                # Check candle data structure
                candle = data['candle_data']
                candle_fields = ['timestamp', 'open', 'high', 'low', 'close', 'volume']
                missing_candle_fields = [field for field in candle_fields if field not in candle]
                
                if missing_candle_fields:
                    self.log_test("BTC Market Data", False, f"Missing candle fields: {missing_candle_fields}")
                    return False
                
                self.log_test("BTC Market Data", True, f"Price: ${data['current_price']}, Analysis: {data.get('analysis', 'None')}")
                return True
                
            else:
                self.log_test("BTC Market Data", False, f"Status code: {response.status_code}, Response: {response.text}")
                return False
                
        except Exception as e:
            self.log_test("BTC Market Data", False, f"Exception: {str(e)}")
            return False

    def test_market_data_eth(self):
        """Test GET /api/market-data/ETHUSDT endpoint"""
        try:
            response = requests.get(f"{self.base_url}/api/market-data/ETHUSDT", timeout=15)
            
            if response.status_code == 200:
                data = response.json()
                
                # Check if we have the expected structure
                required_fields = ['symbol', 'current_price', 'candle_data']
                missing_fields = [field for field in required_fields if field not in data]
                
                if missing_fields:
                    self.log_test("ETH Market Data", False, f"Missing fields: {missing_fields}")
                    return False
                
                # Validate data types and values
                if data['symbol'] != 'ETHUSDT':
                    self.log_test("ETH Market Data", False, f"Wrong symbol: {data['symbol']}")
                    return False
                
                if not isinstance(data['current_price'], (int, float)) or data['current_price'] <= 0:
                    self.log_test("ETH Market Data", False, f"Invalid current_price: {data['current_price']}")
                    return False
                
                self.log_test("ETH Market Data", True, f"Price: ${data['current_price']}, Analysis: {data.get('analysis', 'None')}")
                return True
                
            else:
                self.log_test("ETH Market Data", False, f"Status code: {response.status_code}, Response: {response.text}")
                return False
                
        except Exception as e:
            self.log_test("ETH Market Data", False, f"Exception: {str(e)}")
            return False

    def test_signals_endpoint(self):
        """Test GET /api/signals endpoint"""
        try:
            response = requests.get(f"{self.base_url}/api/signals", timeout=15)
            
            if response.status_code == 200:
                data = response.json()
                
                if not isinstance(data, list):
                    self.log_test("Signals Endpoint", False, f"Expected list, got: {type(data)}")
                    return False
                
                # If we have signals, validate their structure
                if len(data) > 0:
                    signal = data[0]
                    required_fields = ['id', 'symbol', 'timestamp', 'signal_type', 'confidence', 'price']
                    missing_fields = [field for field in required_fields if field not in signal]
                    
                    if missing_fields:
                        self.log_test("Signals Endpoint", False, f"Missing signal fields: {missing_fields}")
                        return False
                    
                    # Validate signal types
                    if signal['signal_type'] not in ['STRONG_BUY', 'STRONG_SELL']:
                        self.log_test("Signals Endpoint", False, f"Invalid signal_type: {signal['signal_type']}")
                        return False
                    
                    # Validate confidence range
                    if not (0 <= signal['confidence'] <= 100):
                        self.log_test("Signals Endpoint", False, f"Invalid confidence: {signal['confidence']}")
                        return False
                
                self.log_test("Signals Endpoint", True, f"Retrieved {len(data)} signals")
                return True
                
            else:
                self.log_test("Signals Endpoint", False, f"Status code: {response.status_code}, Response: {response.text}")
                return False
                
        except Exception as e:
            self.log_test("Signals Endpoint", False, f"Exception: {str(e)}")
            return False

    async def test_websocket_connection(self):
        """Test WebSocket connection and message reception"""
        try:
            ws_url = self.base_url.replace('https://', 'wss://').replace('http://', 'ws://') + '/api/ws'
            print(f"🔍 Testing WebSocket connection to: {ws_url}")
            
            async with websockets.connect(ws_url, timeout=10) as websocket:
                print("✅ WebSocket connected successfully")
                
                # Send a ping message to keep connection alive
                await websocket.send("ping")
                
                # Wait for messages for up to 30 seconds
                messages_received = []
                start_time = time.time()
                
                try:
                    while time.time() - start_time < 30:
                        try:
                            message = await asyncio.wait_for(websocket.recv(), timeout=5.0)
                            parsed_message = json.loads(message)
                            messages_received.append(parsed_message)
                            print(f"📨 Received WebSocket message: {parsed_message.get('type', 'unknown')}")
                            
                            # If we received both types of messages, we can stop early
                            message_types = {msg.get('type') for msg in messages_received}
                            if 'market_update' in message_types:
                                break
                                
                        except asyncio.TimeoutError:
                            continue
                            
                except Exception as e:
                    print(f"⚠️ WebSocket message reception error: {e}")
                
                if messages_received:
                    self.log_test("WebSocket Connection", True, f"Received {len(messages_received)} messages")
                    
                    # Validate message structure
                    for msg in messages_received:
                        if msg.get('type') == 'market_update':
                            data = msg.get('data', {})
                            if 'symbol' in data and 'current_price' in data:
                                print(f"✅ Valid market_update for {data['symbol']}: ${data['current_price']}")
                            else:
                                print(f"⚠️ Invalid market_update structure: {data}")
                        
                        elif msg.get('type') == 'strong_signal':
                            data = msg.get('data', {})
                            if 'symbol' in data and 'signal_type' in data:
                                print(f"✅ Valid strong_signal for {data['symbol']}: {data['signal_type']}")
                            else:
                                print(f"⚠️ Invalid strong_signal structure: {data}")
                    
                    return True
                else:
                    self.log_test("WebSocket Connection", False, "No messages received within timeout")
                    return False
                    
        except Exception as e:
            self.log_test("WebSocket Connection", False, f"Exception: {str(e)}")
            return False

    def run_websocket_test(self):
        """Run WebSocket test in asyncio event loop"""
        try:
            return asyncio.run(self.test_websocket_connection())
        except Exception as e:
            self.log_test("WebSocket Connection", False, f"Asyncio error: {str(e)}")
            return False

    def run_all_tests(self):
        """Run all backend API tests"""
        print("🚀 Starting CryptoSignal AI Backend Tests")
        print("=" * 50)
        
        # Test all endpoints
        self.test_root_endpoint()
        self.test_market_data_btc()
        self.test_market_data_eth()
        self.test_signals_endpoint()
        
        # Test WebSocket
        self.run_websocket_test()
        
        # Print summary
        print("\n" + "=" * 50)
        print("📊 TEST SUMMARY")
        print("=" * 50)
        print(f"Tests Run: {self.tests_run}")
        print(f"Tests Passed: {self.tests_passed}")
        print(f"Tests Failed: {self.tests_run - self.tests_passed}")
        print(f"Success Rate: {(self.tests_passed/self.tests_run)*100:.1f}%")
        
        if self.tests_passed == self.tests_run:
            print("🎉 All tests passed!")
            return 0
        else:
            print("❌ Some tests failed. Check the details above.")
            return 1

def main():
    tester = CryptoSignalAPITester()
    return tester.run_all_tests()

if __name__ == "__main__":
    sys.exit(main())