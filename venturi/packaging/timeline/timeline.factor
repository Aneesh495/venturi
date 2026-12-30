! Copyright (C) 2026 Aneesh Krishna.
! See LICENSE for copyright and license details.
!
! 64-bit continuous media timeline coordinator and clock drift compensator.
! Resolves 33-bit broadcast PCR/PTS rollover (26.5h wrap), smooths jitter,
! and guarantees monotonic baseMediaDecodeTime progression for CMAF tfdt boxes.

USING: accessors arrays continuations kernel locals math math.functions math.order
sequences venturi.common.types venturi.common.utils ;
IN: venturi.packaging.timeline

! Constant for 33-bit MPEG timestamp modulus (2^33 = 8589934592)
CONSTANT: PTS_MODULUS 8589934592
CONSTANT: PTS_HALF_MODULUS 4294967296
CONSTANT: DEFAULT_DISCONTINUITY_THRESHOLD 90000 ! 1 second at 90kHz

! Stateful continuous timeline tracker for a media stream.
TUPLE: media-timeline
    { timescale integer }
    { initial-pts object }          ! first seen raw timestamp or f
    { last-raw-pts integer }        ! previous raw timestamp
    { continuous-time integer }     ! monotonically accumulating ticks
    { rollover-count integer }      ! number of 33-bit wraps detected
    { discon-threshold integer } ;

: <media-timeline> ( timescale -- timeline )
    media-timeline new
        swap >>timescale
        f >>initial-pts
        0 >>last-raw-pts
        0 >>continuous-time
        0 >>rollover-count
        DEFAULT_DISCONTINUITY_THRESHOLD >>discon-threshold ;

! Checks if the delta between current and previous raw PTS exceeds discontinuity limit.
:: discontinuity? ( timeline raw-pts -- ? )
    timeline initial-pts>> [
        ! Measure the shortest distance on the circular timestamp domain.
        raw-pts timeline last-raw-pts>> - abs PTS_MODULUS mod :> delta
        delta PTS_MODULUS delta - min timeline discon-threshold>> >
    ] [ f ] if ;

! Feeds a raw sample timestamp into the timeline, returning continuous 64-bit decode time.
:: advance-timeline ( timeline raw-pts sample-duration -- continuous-pts )
    timeline initial-pts>> [
        ! Resolve each sample relative to the latest accepted raw timestamp.
        ! A late sample from before a wrap belongs to the preceding epoch,
        ! not the next one; do not move the reference clock backward.
        raw-pts timeline last-raw-pts>> - :> difference
        timeline rollover-count>> :> epoch!
        difference PTS_HALF_MODULUS neg < [
            epoch 1 + epoch!
        ] when
        difference PTS_HALF_MODULUS > [
            epoch 1 - epoch!
        ] when
        epoch PTS_MODULUS * raw-pts + :> unwrapped-pts
        timeline rollover-count>> PTS_MODULUS * timeline last-raw-pts>> + :> latest
        unwrapped-pts latest >= [
            timeline epoch >>rollover-count drop
            timeline raw-pts >>last-raw-pts drop
        ] when
        timeline initial-pts>> :> init-pts
        unwrapped-pts init-pts - :> delta-from-start

        ! Ensure strict monotonicity
        delta-from-start timeline continuous-time>> max :> monotonic-pts
        monotonic-pts :> pts-to-return

        timeline monotonic-pts sample-duration + >>continuous-time drop
        pts-to-return
    ] [
        ! First timestamp initializes the base clock
        timeline raw-pts >>initial-pts drop
        timeline raw-pts >>last-raw-pts drop
        timeline sample-duration >>continuous-time drop
        0
    ] if ;

! Rescales all samples in an array from source timescale to destination timescale.
:: rescale-samples ( samples src-timescale dst-timescale -- rescaled )
    samples [
        :> s
        s pts>> src-timescale dst-timescale rescale-time :> new-pts
        s dts>> src-timescale dst-timescale rescale-time :> new-dts
        s duration>> src-timescale dst-timescale rescale-time :> new-dur
        s track-id>> new-pts new-dts new-dur s size>> s flags>> s data>> <media-sample>
    ] { } map-as ;

! A bounded pure duration partition in abstract integer timebases. This
! does not infer a timeline origin or change rescale-samples semantics.
CONSTANT: MAX_DURATION_PARTITION 65536

:: validate-duration-partition ( durations src-timescale dst-timescale -- )
    src-timescale integer? dst-timescale integer? and
        [ "timescales must be integers" throw ] unless
    src-timescale 0 > dst-timescale 0 > and
        [ "timescales must be positive" throw ] unless
    durations length MAX_DURATION_PARTITION <=
        [ "duration partition exceeds maximum length" throw ] unless
    durations [ dup integer? [ 0 >= ] [ drop f ] if ] all?
        [ "durations must be nonnegative integers" throw ] unless ;

! Preserve the truncated scaled total relative to an explicit source
! origin. This also makes adjacent independently rescaled partitions
! compose: their shared endpoint is rounded once, in absolute ticks.
:: rescale-duration-partition-from ( durations origin src-timescale dst-timescale -- scaled )
    durations src-timescale dst-timescale validate-duration-partition
    origin integer? [ "partition origin must be an integer" throw ] unless
    origin 0 >= [ "partition origin must be nonnegative" throw ] unless
    origin :> prefix!
    origin src-timescale dst-timescale rescale-time :> previous!
    durations [
        :> duration
        prefix duration + prefix!
        prefix src-timescale dst-timescale rescale-time :> endpoint
        endpoint previous -
        endpoint previous!
    ] { } map-as ;

:: rescale-duration-partition ( durations src-timescale dst-timescale -- scaled )
    durations 0 src-timescale dst-timescale rescale-duration-partition-from ;

! Half-open inverse integer range for floor(source * dst / src) = endpoint.
! An empty range (lower = upper) denotes a skipped destination tick.
:: duration-endpoint-preimage ( endpoint src-timescale dst-timescale -- lower upper )
    { } src-timescale dst-timescale validate-duration-partition
    endpoint integer? [ "endpoint must be an integer" throw ] unless
    endpoint 0 >= [ "endpoint must be nonnegative" throw ] unless
    endpoint src-timescale * dst-timescale 1 - + dst-timescale /i
    endpoint 1 + src-timescale * dst-timescale 1 - + dst-timescale /i ;

! Source-bound, pure arithmetic receipt. Slots cannot be reassigned; input
! and result arrays are copied to avoid sharing the caller's input storage.
! A receipt is a calculation claim, not authenticated external provenance.
TUPLE: duration-receipt
    { source-origin integer read-only }
    { source-timescale integer read-only }
    { target-timescale integer read-only }
    { source-durations array read-only }
    { target-durations array read-only }
    { target-origin integer read-only }
    { source-end integer read-only }
    { target-end integer read-only } ;

:: make-duration-receipt ( durations origin src-timescale dst-timescale -- receipt )
    durations origin src-timescale dst-timescale rescale-duration-partition-from :> scaled
    origin src-timescale dst-timescale rescale-time :> start
    origin src-timescale dst-timescale
    durations >array clone scaled >array clone
    start origin durations sum + start scaled sum + duration-receipt boa ;

! Exact characterization of a floor result, using only integer inequalities.
:: endpoint-inequality? ( source target src-timescale dst-timescale -- ? )
    source dst-timescale * :> numerator
    target src-timescale * :> lower
    lower numerator <= numerator lower src-timescale + < and ;

! Verify independently of the partition-producing routine. A shared total
! is insufficient: every cumulative endpoint must satisfy the floor bounds.
:: check-duration-receipt ( receipt -- ? )
    receipt source-durations>> :> source
    receipt target-durations>> :> target
    receipt source-timescale>> :> src
    receipt target-timescale>> :> dst
    source src dst validate-duration-partition
    target src dst validate-duration-partition
    source length target length =
        [ "partition receipt lengths differ" throw ] unless
    receipt source-origin>> :> s!
    receipt target-origin>> :> d!
    s 0 >= d 0 >= and
        [ "receipt origins must be nonnegative" throw ] unless
    s d src dst endpoint-inequality? :> valid!
    source target [
        :> ( a b )
        s a + s!
        d b + d!
        valid s d src dst endpoint-inequality? and valid!
    ] 2each
    valid s receipt source-end>> = and d receipt target-end>> = and ;

:: replay-duration-receipt ( receipt -- ? )
    receipt duration-receipt? [
        [ receipt check-duration-receipt ] [ drop f ] recover
    ] [ f ] if ;
