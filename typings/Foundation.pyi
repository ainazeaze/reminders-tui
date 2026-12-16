"""Subset of the runtime-generated PyObjC module used by the app."""

from typing import Any

NSCalendarIdentifierGregorian: str
NSDateComponentUndefined: int

class NSDateComponents:
    @classmethod
    def alloc(cls) -> Any: ...

class NSCalendar:
    @classmethod
    def calendarWithIdentifier_(cls, name: str) -> Any: ...

class NSNotificationCenter:
    @classmethod
    def defaultCenter(cls) -> Any: ...

class NSRunLoop:
    @classmethod
    def currentRunLoop(cls) -> Any: ...

class NSDate:
    @classmethod
    def dateWithTimeIntervalSinceNow_(cls, seconds: float) -> Any: ...

class NSTimeZone:
    @classmethod
    def timeZoneWithName_(cls, name: str) -> "NSTimeZone": ...
