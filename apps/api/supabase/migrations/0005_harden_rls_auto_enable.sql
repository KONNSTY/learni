-- This is an event-trigger helper, not an RPC. It must not be callable through the Data API.
revoke execute on function public.rls_auto_enable() from public, anon, authenticated;
