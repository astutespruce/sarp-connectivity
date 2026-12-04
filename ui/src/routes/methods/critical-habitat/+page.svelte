<script lang="ts">
	import { HeaderImage } from '#lib/components/image/index.js'
	import { Alert } from '#lib/components/alert/index.js'
	import { SITE_NAME } from '#lib/config/constants.js'
</script>

<svelte:head>
	<title>Critical habitat | {SITE_NAME}</title>
</svelte:head>

<HeaderImage
	author="Appalachian elktoe. Photo: U.S. Fish & Wildlife Service Southeast Region."
	url="https://www.flickr.com/photos/usfwssoutheast/33643109826/"
>
	<enhanced:img src="#images/33643109826_51296358b0_k.jpg" alt="" />
</HeaderImage>

<div class="page-content">
	<h1>Freshwater animal critical habitat</h1>

	<p class="mt-8">
		Critical habitat identifies specific areas that are considered to be essential to conservation
		of a given federally-listed Endangered or Threatened species.
		<br /><br />
		We compiled federally-designated critical habitat data from the National Oceanic and Atmospheric
		Administration - National Marine Fisheries Service (NMFS) and U.S. Fish and Wildlife Service (USFWS)
		for freshwater animal species. We attributed these data to NHDPlusHR high resolution flowlines for
		analysis in this tool. These data are intended to support exploring and prioritizing aquatic barriers
		that have associated critical habitat.
	</p>

	<Alert title="Warning" class="mt-8 mb-12 text-lg">
		<p class="text-base mt-2">
			Because these data are attributed to NHDPlusHR flowlines, they are not the same as the legally
			designated critical habitat for each species. Furthermore, critical habitat for several
			species is characterized as "wherever present" and does not necessarily indicate the species
			is present at a given location. These data can be interpreted as being on or near critical
			habitat as mapped for the species but <b>must not be used for legal purposes</b> or for accurately
			identifying critical habitat. Critical habitat has a specific legal meaning and these data are
			only intended to be a reasonable approximation.
		</p>
	</Alert>

	<h2 class="mt-12">Methods</h2>

	<p class="mt-2">
		The overall goal of the following methods is to identify NHDPlusHR flowlines that sufficiently
		overlap with designated, final critical habitat for each species included in the analysis. The
		specific methods varied based on the specific data source as described below.
	</p>

	<h3 class="mt-8">NMFS critical habitat linework for diadromous fish species</h3>
	<ol class="mt-4">
		<li>
			Extracted salmonid and sturgeon species from the NMFS critical habitat linework dataset and
			normalized species names for consistency with the USFWS data below. Each species was processed
			individually according to the following steps.
		</li>
		<li>
			Calculated all pairs between high resolution flowlines and a 100 meter buffer around critical
			habitat lines.
		</li>
		<li>
			Any high resolution flowlines where both their upstream and downstream endpoints were within 1
			meter of critical habitat lines that were not canals (identified by NHD FType and name) or
			network loops were retained has high resolution critical habitat lines.
		</li>
		<li>
			Calculated the total amount of overlap between each flowline and all overlapping buffers
			around critical habitat lines. Any high resolution flowlines with &ge;65% overlap and &ge;10
			meters of overlap were considered candidate matches.
		</li>
		<li>
			These candidates were analyzed to identify any short segments that are the downstream segments
			of high resolution flowlines (tributaries) that would not otherwise be included. These are
			typically represented as short segments that connect an incoming tributary from the river bank
			to the center line of a larger river. Any short segments &le;100 meters in length that were
			marked as artificial connectors (FType 558) were iteratively removed if they joined to an
			upstream flowline not included as matches or candidate matches using the steps above. The
			iterative method allowed back-pruning of these segments where they formed a chain of short
			segments that ultimlately joined to a tributary that would otherwise not be included. Any
			candidate matches not removed here were retained as matches.
		</li>
		<li>
			Constructed a linear graph (network) in the downstream flow direction between all high
			resolution flowlines included in the analysis. Identified the downstream-most endpoints of
			each contiguous set of high resolution flowlines marked as critical habitat above (starting
			points) and marked all upstream-most points of high resolution critical habitat flowlines
			(ending points) as well as any flowlines that terminate in the ocean. Traversed the network
			from the starting points to the ending points to identify contiguous paths that would bridge
			the gaps between otherwise disconnected sections of habitat, because each diadromous species
			included here is expected to have a route to/from the ocean.
		</li>
		<li>
			Calculated the total amount of overlap for all high resolution flowlines in each path and a
			200 meter buffer around critical habitat lines. Retained high resolution flowlines in any
			paths with &ge;50% total overlap. This helps exclude any paths on reaches that are
			intentionally, legally excluded from critical habitat, but allows filling gaps in the network
			that are simply the result of poor proximity between high resolution flowlines and the
			critical habitat lines.
		</li>
		<li>
			All high resolution flowlines for each species extracted above were attributed with the
			species name for aggregation into the multi-species critical habitat dataset here.
		</li>
	</ol>

	<h3 class="mt-12">NMFS critical habitat polygons</h3>

	<ol class="mt-4">
		<li>
			Extracted salmonid and sturgeon species from the NMFS critical habitat polygon dataset and
			normalized species names for consistency with the USFWS data below. Each species was processed
			individually according to the following steps.
		</li>
		<li>
			Identified all high resolution flowlines with &gt;65% overlap with the critical habitat
			polygons. These were attributed with the species name for aggregation into the multi-species
			critical habitat dataset here.
		</li>
	</ol>

	<h3 class="mt-12">USFWS critical habitat polygons</h3>

	<ol class="mt-4">
		<li>
			Extracted freshwater animal species from the USFWS critical habitat polygon dataset. These
			include all fish, clams, and selected snail, reptile, crustacean, and insect species that are
			fluvial obligates. Normalized species names to remove old taxonomic aliases. Each species was
			processed individually according to the following steps.
		</li>
		<li>
			Identified all high resolution flowlines with &gt;65% overlap with the critical habitat
			polygons. These were attributed with the species name for aggregation into the multi-species
			critical habitat dataset here.
		</li>
	</ol>

	<h2 class="mt-12">Caveats</h2>

	<ul class="mt-2">
		<li>
			Critical habitat data are not available for all federally-listed freshwater species.
			Furthermore, we only included final designated critical habitat and did not include proposed
			critical habitat.
		</li>
		<li>
			Due to the network filling methods above for bridging gaps by traversing the network in the
			flow direction between otherwise disconnected reaches of habitat, it is possible that certain
			areas that were legally excluded from critical habitat in the source linework were marked as
			critical habitat flowlines here. We visually reviewed the data to ensure that large,
			intentional gaps in critical habitat due to land owner or other legal designation were not
			filled with these methods, but we did not necessarily catch all instances where short
			stretches may have been filled.
		</li>
	</ul>
</div>
