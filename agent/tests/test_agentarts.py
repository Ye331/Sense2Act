import unittest
from unittest.mock import Mock
import requests
from sense2act.bridge.agentarts import AgentArtsConfig, AgentArtsRuntime, RuntimeUnavailable, RuntimeOutcomeUnknown


class RuntimeTest(unittest.TestCase):
    def test_missing_credentials_blocks(self):
        with self.assertRaises(RuntimeUnavailable):
            AgentArtsRuntime(AgentArtsConfig("", "", ""))

    def test_unsafe_endpoint_blocks(self):
        with self.assertRaises(RuntimeUnavailable):
            AgentArtsRuntime(AgentArtsConfig("http://example.com/invocations", "secret", "v1"))

    def test_response_is_not_success(self):
        transport = Mock()
        transport.post.return_value = Mock(status_code=200, headers={}, text=(
            'data: {"event":"start"}\n\n'
            'data: {"event":"summary_response","content":"plan only","executionId":"run-1"}\n\n'
            'data: {"event":"done"}\n\n'))
        runtime = AgentArtsRuntime(AgentArtsConfig("https://example.com/runtimes/x/invocations", "secret", "v1"), transport)
        result = runtime.invoke(session_id="execution-attempt-1", instruction="test",
                                context={"test_marker": "visible-in-query"})
        self.assertFalse(result["artifact_verified"])
        self.assertEqual(result["summary"], "plan only")
        self.assertFalse(transport.post.call_args.kwargs["allow_redirects"])
        self.assertEqual(transport.post.call_args.kwargs["headers"]["X-Invoke-Mode"], "published")
        self.assertIn('"test_marker":"visible-in-query"',
                      transport.post.call_args.kwargs["json"]["inputs"]["query"])

    def test_http_200_with_error_event_fails_closed(self):
        transport = Mock()
        transport.post.return_value = Mock(status_code=200, headers={}, text=(
            'data: {"event":"start"}\n\n'
            'data: {"event":"error","data":{"message":"model unavailable"}}\n\n'
            'data: {"event":"done"}\n\n'))
        runtime = AgentArtsRuntime(AgentArtsConfig("https://example.com/runtimes/x/invocations", "secret", "v1"), transport)
        with self.assertRaises(RuntimeUnavailable):
            runtime.invoke(session_id="attempt", instruction="test", context={})

    def test_truncated_stream_is_unknown(self):
        transport = Mock()
        transport.post.return_value = Mock(status_code=200, headers={}, text=(
            'data: {"event":"summary_response","content":"maybe"}\n\n'))
        runtime = AgentArtsRuntime(AgentArtsConfig("https://example.com/runtimes/x/invocations", "secret", "v1"), transport)
        with self.assertRaises(RuntimeOutcomeUnknown):
            runtime.invoke(session_id="attempt", instruction="test", context={})

    def test_timeout_never_retries(self):
        transport = Mock()
        transport.post.side_effect = requests.Timeout("secret")
        runtime = AgentArtsRuntime(AgentArtsConfig("https://example.com/runtimes/x/invocations", "secret", "v1"), transport)
        with self.assertRaisesRegex(RuntimeOutcomeUnknown, "结果未知"):
            runtime.invoke(session_id="attempt", instruction="test", context={})
        self.assertEqual(transport.post.call_count, 1)
