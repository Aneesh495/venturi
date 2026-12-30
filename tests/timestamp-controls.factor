USING: accessors arrays command-line continuations io io.streams.string kernel locals math math.functions
namespaces sequences venturi.common.types venturi.packaging.timeline
venturi.packaging.duration-preview ;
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

! Independent absolute endpoint oracle: no incremental carry arithmetic.
:: literal-partition-from ( durations origin src dst -- scaled )
    durations length <iota> [
        :> i
        durations i 1 + head sum origin + dst * src / floor >integer
        durations i head sum origin + dst * src / floor >integer -
    ] { } map-as ;

:: partition-split-control ( a b c origin src dst -- )
    a b c 3array origin src dst rescale-duration-partition-from :> actual
    actual a b c 3array origin src dst literal-partition-from =
        [ "absolute partition mismatch" throw ] unless
    a 1array origin src dst rescale-duration-partition-from
    b c 2array origin a + src dst rescale-duration-partition-from append
    actual = [ "split partition mismatch" throw ] unless
    a b + c 2array origin src dst rescale-duration-partition-from
    actual first actual second + actual third 2array =
        [ "merged adjacent interval mismatch" throw ] unless ;

:: inverse-control ( endpoint src dst -- )
    endpoint src dst duration-endpoint-preimage :> ( lower upper )
    128 <iota> [ :> n n src dst rescale-time endpoint = ] filter
    128 <iota> [ :> n n lower >= n upper < and ] filter =
        [ "inverse endpoint preimage mismatch" throw ] unless ;

:: run-interval-controls ( -- )
    5 <iota> [ 1 + :> src
        4 <iota> [ 1 + :> dst
            4 <iota> [ :> origin
                4 <iota> [ :> a
                    4 <iota> [ :> b
                        4 <iota> [ :> c
                            a b c origin src dst partition-split-control
                        ] each
                    ] each
                ] each
            ] each
            16 <iota> [ :> q q src dst inverse-control ] each
        ] each
    ] each
    "5120 offset, split and merge partition controls" print
    "320 exact inverse endpoint preimages" print
    { 1 2 3 } 9007199254740993 1001 30000 rescale-duration-partition-from
    { 1 2 3 } 9007199254740993 1001 30000 literal-partition-from =
        "large absolute origin remains exact" expect
    [ { 1 } -1 3 2 rescale-duration-partition-from drop f ] [ drop t ] recover
        "negative origin rejected" expect
    [ -1 3 2 duration-endpoint-preimage 2drop f ] [ drop t ] recover
        "negative endpoint rejected" expect ;

:: tamper-target ( receipt scaled -- altered )
    receipt source-origin>> receipt source-timescale>> receipt target-timescale>>
    receipt source-durations>> scaled receipt target-origin>>
    receipt source-end>> receipt target-end>> duration-receipt boa ;

:: run-receipt-controls ( -- )
    { 1 1 1 } 0 3 2 make-duration-receipt :> small
    small replay-duration-receipt "canonical receipt independently replays" expect
    small target-durations>> { 0 1 1 } = "receipt retains exact partition" expect
    small { 1 0 1 } tamper-target replay-duration-receipt not
        "same-total altered interior endpoint rejected" expect
    small { 0 2 0 } tamper-target replay-duration-receipt not
        "second same-total altered interior endpoint rejected" expect
    small { 0 1 } tamper-target replay-duration-receipt not
        "shortened receipt rejected" expect
    small { 0 1 -1 } tamper-target replay-duration-receipt not
        "negative target duration rejected" expect
    small source-origin>> small source-timescale>> small target-timescale>>
    small source-durations>> small target-durations>> small target-origin>>
    small source-end>> small target-end>> 1 + duration-receipt boa
    replay-duration-receipt not "tampered terminal endpoint rejected" expect
    small source-origin>> small source-timescale>> small target-timescale>>
    small source-durations>> small target-durations>> 1
    small source-end>> small target-end>> duration-receipt boa
    replay-duration-receipt not "tampered target origin rejected" expect
    f replay-duration-receipt not "nonreceipt rejected" expect
    5 <iota> [ 1 + :> src
        4 <iota> [ 1 + :> dst
            4 <iota> [ :> a
                4 <iota> [ :> b
                    4 <iota> [ :> c
                        a b c 3array :> ds
                        ds 7 src dst make-duration-receipt :> receipt
                        receipt replay-duration-receipt
                        [ "receipt replay failed" throw ] unless
                        receipt target-durations>> ds 7 src dst literal-partition-from =
                        [ "receipt differs from literal endpoints" throw ] unless
                    ] each
                ] each
            ] each
        ] each
    ] each
    "1280 independent receipt replays" print
    { 9007199254740993 0 1 } 9007199254740993 1001 30000 make-duration-receipt
    replay-duration-receipt "bignum receipt replays exactly" expect ;

:: run-preview-controls ( -- )
    { "3" "2" "0" "1" "1" "1" } duration-preview-text
    "venturi.duration-partition.v1 source-scale=3 target-scale=2 source-origin=0 target-origin=0 source=[1,1,1] target=[0,1,1] source-end=3 target-end=2 verified=true" =
        "preview emits verified canonical receipt" expect
    { "3" "2" "1" "1" "1" "1" } duration-preview-text
    "venturi.duration-partition.v1 source-scale=3 target-scale=2 source-origin=1 target-origin=0 source=[1,1,1] target=[1,1,0] source-end=4 target-end=2 verified=true" =
        "preview preserves explicit starting origin" expect
    { "3" "2" "0" "1" "1" "1" } command-line
    [ [ duration-preview-main ] with-string-writer ] with-variable
    "venturi.duration-partition.v1 source-scale=3 target-scale=2 source-origin=0 target-origin=0 source=[1,1,1] target=[0,1,1] source-end=3 target-end=2 verified=true\n" =
        "actual preview main prints the exact canonical receipt" expect
    [ { "3" "2" "0" "x" } duration-preview-text drop f ] [ drop t ] recover
        "preview rejects malformed integer" expect
    [ { "3" "2" "0" } duration-preview-text drop f ] [ drop t ] recover
        "preview rejects empty input" expect
    [ { "3" "2" "0" "-1" } duration-preview-text drop f ] [ drop t ] recover
        "preview rejects negative duration" expect
    [ { "3" "2" "0" "1.5" } duration-preview-text drop f ] [ drop t ] recover
        "preview rejects fractional input" expect ;

:: run-rollover-order-controls ( -- )
    90000 <media-timeline> :> timeline
    timeline PTS_MODULUS 100 - 10 advance-timeline 0 =
        "first synthetic timestamp starts at zero" expect
    timeline 50 10 advance-timeline 150 =
        "forward wrap advances by 150 ticks" expect
    timeline PTS_MODULUS 20 - 10 advance-timeline 160 =
        "late prior-epoch sample does not jump an epoch" expect
    timeline 60 10 advance-timeline 170 =
        "next current-epoch sample does not count rollover twice" expect
    timeline rollover-count>> 1 =
        "one forward wrap stays one after reordering" expect
    timeline 80 10 advance-timeline 180 =
        "normal progression stays monotone after late sample" expect ;

run-controls
run-rollover-order-controls
run-partition-controls
run-interval-controls
run-receipt-controls
run-preview-controls
