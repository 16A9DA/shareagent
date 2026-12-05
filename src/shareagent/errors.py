# Exception types raised by shareagent.
#
# Each failure mode has its own type so the transport layer can map it to a
# precise error message for the client instead of catching broad exceptions.


# Base class for every expected failure; carries a client-safe message.
class ShareAgentError(Exception):
    pass


# An inbound message failed boundary validation.
class InvalidMessage(ShareAgentError):
    pass


# The sender's role does not allow the requested action.
class PermissionDenied(ShareAgentError):
    pass


# The online member cap was reached.
class RoomFull(ShareAgentError):
    pass


# No session exists for the given id.
class UnknownSession(ShareAgentError):
    pass


# A host token or guest secret did not match.
class BadCredentials(ShareAgentError):
    pass


# The invite link was revoked, expired, or the session ended.
class LinkRevoked(ShareAgentError):
    pass


# A member or queue item referenced by a message does not exist.
class UnknownTarget(ShareAgentError):
    pass


# A queue item cannot move to the requested status from its current one.
class InvalidTransition(ShareAgentError):
    pass
