! Offline, bounded, synthetic integer duration arithmetic. No media IO.
USING: accessors arrays command-line io kernel locals math math.parser
namespaces sequences strings venturi.packaging.timeline ;
IN: venturi.packaging.duration-preview

: duration-list>text ( durations -- str )
    [ number>string ] map "," join "[" swap append "]" append ;

:: duration-receipt>text ( receipt -- text )
    receipt replay-duration-receipt
        [ "duration receipt did not replay" throw ] unless
    "venturi.duration-partition.v1 source-scale="
    receipt source-timescale>> number>string append
    " target-scale=" append receipt target-timescale>> number>string append
    " source-origin=" append receipt source-origin>> number>string append
    " target-origin=" append receipt target-origin>> number>string append
    " source=" append receipt source-durations>> duration-list>text append
    " target=" append receipt target-durations>> duration-list>text append
    " source-end=" append receipt source-end>> number>string append
    " target-end=" append receipt target-end>> number>string append
    " verified=true" append ;

:: duration-preview-text ( args -- text )
    args length 4 >= [ "provide source scale, target scale, origin and durations" throw ] unless
    args length MAX_DURATION_PARTITION 3 + <=
        [ "duration preview exceeds maximum length" throw ] unless
    args [ string>number ] map :> values
    values [ integer? ] all? [ "preview arguments must be integers" throw ] unless
    0 values nth :> src
    1 values nth :> dst
    2 values nth :> origin
    values 3 tail origin src dst make-duration-receipt duration-receipt>text ;

: duration-preview-main ( -- )
    command-line get duration-preview-text print ;

MAIN: duration-preview-main
