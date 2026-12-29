USING: accessors arrays continuations io kernel locals math math.functions
sequences venturi.common.types venturi.packaging.timeline ;
IN: venturi.timestamp-controls

:: expect ( condition label -- )
    condition [ label print ] [ label throw ] if ;

:: run-controls ( -- )
    90000 <media-timeline> :> timeline
    timeline 0 discontinuity? not "initial timestamp is not discontinuous" expect
    timeline PTS_MODULUS 100 - >>initial-pts drop
    timeline PTS_MODULUS 100 - >>last-raw-pts drop
    timeline 100 discontinuity? not "forward rollover is not discontinuous" expect
    timeline 200000 discontinuity? "large forward rollover jump is discontinuous" expect
    timeline 100 >>last-raw-pts drop
    timeline PTS_MODULUS 100 - discontinuity? not "reverse rollover is not discontinuous" expect
    timeline PTS_HALF_MODULUS 100 + discontinuity? "half modulus jump is discontinuous" expect
    timeline 500 >>last-raw-pts drop
    timeline 90000 500 + discontinuity? not "exact threshold is not discontinuous" expect
    timeline 90001 500 + discontinuity? "beyond threshold is discontinuous" expect ;

! Recompute each prefix independently using exact rational arithmetic.
:: literal-partition ( durations src dst -- scaled )
    durations length <iota> [
        :> i
        durations i 1 + head sum dst * src / floor >integer
        durations i head sum dst * src / floor >integer -
    ] { } map-as ;

:: run-partition-controls ( -- )
    { 1 1 1 } 3 2 rescale-duration-partition { 0 1 1 } =
        "fractional partition keeps rounded total" expect
    { 1 1 1 } [ 3 2 rescale-time ] map sum zero?
        "independent duration rounding loses both destination ticks" expect
    { } 3 2 rescale-duration-partition { } =
        "empty partition is empty" expect
    { 0 7 0 1 2 } 5 7 rescale-duration-partition
    { 0 7 0 1 2 } 5 7 literal-partition =
        "zero durations and nonintegral ratios match literal endpoints" expect
    { 9007199254740993 2 9007199254740993 } 1001 30000 rescale-duration-partition
    { 9007199254740993 2 9007199254740993 } 1001 30000 literal-partition =
        "large integer endpoints remain exact" expect
    5 <iota> [
        1 + :> src
        4 <iota> [
            1 + :> dst
            4 <iota> [ :> a
                4 <iota> [ :> b
                    4 <iota> [ :> c
                        a b c 3array :> durations
                        durations src dst rescale-duration-partition
                        durations src dst literal-partition =
                        [ "literal partition mismatch" throw ] unless
                    ] each
                ] each
            ] each
        ] each
    ] each
    "1280 exact literal partition controls" print
    [ { 1 -1 } 3 2 rescale-duration-partition drop f ] [ drop t ] recover
        "negative duration rejected" expect
    [ { 1 } 0 2 rescale-duration-partition drop f ] [ drop t ] recover
        "zero source scale rejected" expect
    [ { 1 } 3 -2 rescale-duration-partition drop f ] [ drop t ] recover
        "negative destination scale rejected" expect
    [ { 1.5 } 3 2 rescale-duration-partition drop f ] [ drop t ] recover
        "fractional duration rejected" expect
    [ { 1 } 3.5 2 rescale-duration-partition drop f ] [ drop t ] recover
        "fractional scale rejected" expect
    [ 65537 0 <array> 3 2 rescale-duration-partition drop f ] [ drop t ] recover
        "oversized partition rejected" expect ;

run-controls
run-partition-controls
