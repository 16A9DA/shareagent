class ShareAgentError(Exception):
    pass


class InvalidMessage(ShareAgentError):
    pass


class PermissionDenied(ShareAgentError):
    pass


class RoomFull(ShareAgentError):
    pass


class UnknownSession(ShareAgentError):
    pass


class BadCredentials(ShareAgentError):
    pass


class LinkRevoked(ShareAgentError):
    pass


class UnknownTarget(ShareAgentError):
    pass


class InvalidTransition(ShareAgentError):
    pass


class HostOffline(ShareAgentError):
    pass
