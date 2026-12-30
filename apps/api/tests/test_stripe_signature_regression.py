"""Provider signature regression tests with synthetic signed fixtures only."""
import hashlib
import hmac
import unittest

from learni_api import stripe_billing as m


class SignatureTests(unittest.TestCase):
    secret="synthetic-secret"
    timestamp=1800000000
    payload=b'{"id":"synthetic-event"}'
    def sign(self):
        return hmac.new(self.secret.encode(),str(self.timestamp).encode()+b"."+self.payload,hashlib.sha256).hexdigest()
    def verify(self,header):
        return m.verify_stripe_signature(self.payload,header,self.secret,now=self.timestamp)
    def test_valid_and_rotation(self):
        self.assertEqual(self.verify(f"t={self.timestamp},v1={'0'*64},v1={self.sign()}"),{"id":"synthetic-event"})
    def test_non_ascii_rejected_without_typeerror(self):
        self.assertIsNone(self.verify(f"t={self.timestamp},v1=é"))
    def test_duplicate_and_noncanonical_timestamps(self):
        for header in [f"t={self.timestamp},t={self.timestamp},v1={self.sign()}",f"t=+{self.timestamp},v1={self.sign()}",f"t={self.timestamp},v1={'x'*8192}"]:
            self.assertIsNone(self.verify(header))
    def test_wrong_hex(self):
        self.assertIsNone(self.verify(f"t={self.timestamp},v1=abc"))
    def test_stale_and_tampered(self):
        self.assertIsNone(m.verify_stripe_signature(self.payload,f"t={self.timestamp},v1={self.sign()}",self.secret,now=self.timestamp+301))
        self.assertIsNone(m.verify_stripe_signature(self.payload+b" ",f"t={self.timestamp},v1={self.sign()}",self.secret,now=self.timestamp))
if __name__=="__main__":
    unittest.main()
