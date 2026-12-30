"""Voice history privacy regression tests; no provider/network calls."""
import asyncio
import types
import unittest
from unittest.mock import AsyncMock

from learni_api.guardrails import wrap_user_text

from learni_api.voice import pipeline as m

ConversationBuffer = m.ConversationBuffer

class Config:
    def get(self,*args,default=None):
        return default

class HistoryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.buffer=ConversationBuffer()
        self.cache=types.SimpleNamespace(get=AsyncMock(return_value=(None,None)))
        self.pipe=m.VoicePipeline(None,None,None,self.cache,Config(),buffer=self.buffer)
        self.good={"say":"Good.","exercise_type":"none","expected_answer":None}
        self.pipe._input_guard=lambda text, inp: None
        self.pipe._llm_turn=AsyncMock(return_value=(self.good,0.0,False))
        self.inp=m.TurnInput("alice","de","A1","en","pro",text="hello")
    async def test_success_history_and_isolation(self):
        result=await self.pipe.turn(self.inp)
        self.assertFalse(result.cancelled)
        self.assertEqual(self.buffer.get("alice","de"),[{"role":"user","content":wrap_user_text("hello")},{"role":"assistant","content":"Good."}])
        self.assertEqual(self.buffer.get("bob","de"),[])
        self.assertEqual(self.buffer._active_turns,{})
    async def test_guarded_input_is_not_sent_or_retained(self):
        self.pipe._input_guard=lambda text,inp: {**self.good,"guard":"moderation"}
        await self.pipe.turn(self.inp)
        self.pipe._llm_turn.assert_not_awaited()
        self.assertEqual(self.buffer.get("alice","de"),[])
    async def test_provider_guarded_fallback_not_retained(self):
        self.pipe._llm_turn.return_value=({**self.good,"guard":"fallback"},1.0,False)
        result=await self.pipe.turn(self.inp)
        self.assertEqual(result.cost_cents,1.0)
        self.assertEqual(self.buffer.get("alice","de"),[])
    async def test_clear_while_tts_pending_cannot_resurrect_history(self):
        entered=asyncio.Event()
        leave=asyncio.Event()
        async def get(*args,**kwargs):
            entered.set()
            await leave.wait()
            return None,None
        self.cache.get.side_effect=get
        task=asyncio.create_task(self.pipe.turn(self.inp))
        await entered.wait()
        self.buffer.clear("alice")
        leave.set()
        result=await task
        self.assertTrue(result.cancelled)
        self.assertEqual(self.buffer.get("alice","de"),[])
        self.assertEqual(self.buffer._active_turns,{})
    async def test_cancel_during_tts_does_not_store_turn(self):
        tok=m.CancelToken()
        async def get(*args,**kwargs):
            tok.cancel()
            return None,None
        self.cache.get.side_effect=get
        result=await self.pipe.turn(self.inp,tok)
        self.assertTrue(result.cancelled)
        self.assertEqual(self.buffer.get("alice","de"),[])
    async def test_old_lease_cannot_overwrite_new_turn(self):
        with self.buffer.turn("alice") as old:
            self.buffer.clear("alice")
            with self.buffer.turn("alice") as new:
                self.buffer.remember("alice","de",[{"role":"user","content":"fresh"}],has_audio=False,lease=new)
                self.buffer.remember("alice","de",[{"role":"user","content":"stale"}],has_audio=True,lease=old)
                self.assertEqual(self.buffer.get("alice","de",lease=old),[])
            self.assertEqual(self.buffer.get("alice","de"),[{"role":"user","content":"fresh"}])
        self.assertEqual(self.buffer._active_turns,{})
    async def test_exception_releases_lease(self):
        self.pipe._llm_turn.side_effect=RuntimeError("synthetic")
        with self.assertRaises(RuntimeError):
            await self.pipe.turn(self.inp)
        self.assertEqual(self.buffer._active_turns,{})

if __name__ == "__main__":
    unittest.main()
